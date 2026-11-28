from datetime import datetime, timezone
from time import sleep

from core.locking import publication_lock
from core.queueing import stored, submit
from core.records import get, insert, need, scan, update
from domain.bench_revisions_service import bump_revision, current_revision
from domain.bench_steps_model import bench_steps
from domain.lead_windows_model import lead_windows
from domain.pieces_model import pieces
from domain.promise_tickets_model import promise_tickets
from domain.skip_polish_model import skip_polish_trials


def trial_skip_polish(conn, user, data):
    from domain.jewel_scope import scope_for
    piece = get(conn, pieces, data.piece, lock=True)
    need(0 <= data.backlog <= 24, '当前排队单数须在 0–24')
    need(len(data.code) <= 58, '试算编号须不超过 58 个字符')
    previous = next((row for row in scan(conn, skip_polish_trials) if row['code'] == data.code), None)
    if previous is not None:
        # Re-read under a row lock so a concurrent confirmation cannot slip
        # between the state check and the overwrite.
        previous = get(conn, skip_polish_trials, data.code, lock=True)
    need(previous is None or previous['state'] != '已确认', '该试算已经确认，请使用新的试算编号')
    detail, signature = scope_for(conn, piece)
    need(detail, '先登记至少一道工序')
    polish = [row for row in detail if row['operation'] == '抛光']
    need(polish, '该饰件没有抛光工序，无法试算')
    others = [row for row in detail if row['operation'] != '抛光']
    need(others, '该饰件除抛光外没有其他工序，无法比较')
    minutes = sum(row['minutes'] for row in detail)
    need(minutes <= 360, '工台分钟超过历史支持范围')
    revision = current_revision(conn, piece['code'])
    payload = {'trial': data.code, 'piece': piece['code'], 'revision': revision,
               'signature': signature, 'backlog': data.backlog, 'minutes': minutes,
               'polish_minutes': sum(row['minutes'] for row in polish),
               'mass': piece['mass_g'], 'stones': piece['stone_count']}
    job = submit(user, payload, kind='skip_polish')
    values = {'piece': piece['code'], 'backlog': data.backlog, 'revision': revision,
              'signature': signature, 'state': '试算中', 'token': job['token'],
              'keep_upper_days': None, 'skip_upper_days': None, 'earlier_days': None,
              'comparison': None, 'estimate': None, 'detail': None, 'confirmed_at': None}
    if previous is None:
        insert(conn, skip_polish_trials, code=data.code, **values)
    else:
        # 重算就地替换旧试算：工序变动后必须重新计算，旧结果不再可用。
        update(conn, skip_polish_trials, data.code, **values)
    return {'code': data.code, 'piece': piece['code'], 'token': job['token'],
            'status': job['status'], 'revision': revision}


def record_result(token, outcome):
    """Worker hook: copy both upper limits onto the trial row.

    The computation record lives in Redis for one day only. Persisting the
    comparison here keeps the two originally estimated upper limits queryable
    at the counter afterwards, including after the trial has been confirmed.
    """
    from core.db import transaction
    # The API inserts the trial row in the same transaction that queues the job,
    # so the worker can briefly win the race and see no row yet.
    for attempt in range(41):
        with transaction() as conn:
            row = conn.execute(skip_polish_trials.select()
                               .where(skip_polish_trials.c.token == token)
                               .with_for_update()).mappings().first()
            if row is not None:
                if row['state'] != '试算中':
                    return
                if outcome['status'] != 'ready':
                    conn.execute(skip_polish_trials.update()
                                 .where(skip_polish_trials.c.token == token)
                                 .values(state='已拒绝', comparison=None, detail=outcome.get('detail')))
                    return
                result = outcome['result']
                conn.execute(skip_polish_trials.update()
                             .where(skip_polish_trials.c.token == token)
                             .values(state='待确认', keep_upper_days=result['keep_upper_days'],
                                     skip_upper_days=result['skip_upper_days'],
                                     earlier_days=result['earlier_days'], comparison=result))
                return
        if attempt < 40:
            sleep(0.05)


def _hydrate(conn, trial):
    """Pull a finished computation into the trial row if the worker hook missed it.

    The worker normally persists the comparison, but confirmation must not depend
    on that hook having won its race with the API transaction.
    """
    if trial['state'] != '试算中':
        return trial
    try:
        record = stored(trial['token'])
    except Exception:
        return trial
    if not record:
        return trial
    if record.get('status') == 'ready':
        result = record['result']
        return update(conn, skip_polish_trials, trial['code'], state='待确认',
                      keep_upper_days=result['keep_upper_days'],
                      skip_upper_days=result['skip_upper_days'],
                      earlier_days=result['earlier_days'], comparison=result)
    if record.get('status') == 'rejected':
        return update(conn, skip_polish_trials, trial['code'], state='已拒绝',
                      comparison=None, detail=record.get('detail'))
    return trial


def list_trials(conn):
    """Return trials plus whether their bound operations are still current.

    A stale trial must be recomputed even when the operation list looks the same
    as before, which is why the monotonic revision — not just the signature — is
    part of the staleness check.
    """
    from domain.jewel_scope import scope_for
    rows = [_hydrate(conn, row) for row in scan(conn, skip_polish_trials)]
    current = {}
    for row in rows:
        piece = get(conn, pieces, row['piece'])
        if row['piece'] not in current:
            current[row['piece']] = (current_revision(conn, piece['code']), scope_for(conn, piece)[1])
        revision, signature = current[row['piece']]
        row['stale'] = (row['state'] in ('试算中', '待确认')
                        and (revision != row['revision'] or signature != row['signature']))
    return rows


def confirm_skip_polish(conn, user, data):
    from domain.jewel_scope import scope_for
    # Every ticket issuance and polish removal takes the same lock first, so the
    # first one to finish wins and the other observes its committed result.
    publication_lock(conn)
    trial = get(conn, skip_polish_trials, data.code, lock=True)
    piece = get(conn, pieces, trial['piece'], lock=True)
    if trial['state'] == '已确认':
        # Confirmation retry returns the first outcome without removing the
        # operation or archiving the window a second time.
        window = get(conn, lead_windows, trial['estimate']) if trial['estimate'] else None
        return trial | {'window': window}
    trial = _hydrate(conn, trial)
    need(trial['state'] != '已拒绝', trial.get('detail') or '试算被拒绝，请调整输入后重试')
    need(trial['state'] == '待确认', '试算尚未完成，无法确认')
    need(trial['comparison'], '试算结果缺失，请重新试算')
    need(current_revision(conn, piece['code']) == trial['revision'], '工序已经变化，请重新试算')
    detail, signature = scope_for(conn, piece)
    need(signature == trial['signature'], '工序已经变化，请重新试算')
    active = [row for row in scan(conn, promise_tickets)
              if row['piece'] == piece['code'] and row['state'] == '现行']
    need(not active, '饰件已有现行承诺票，保留抛光')
    polish = [row for row in detail if row['operation'] == '抛光']
    need(polish, '抛光工序已经撤销，无需重复确认')
    # Removing the polish operation and archiving the new window commit together.
    conn.execute(bench_steps.delete().where(bench_steps.c.code == polish[0]['code']))
    _, new_signature = scope_for(conn, piece)
    comparison = trial['comparison']
    estimate = f'{trial["code"]}-EST'
    window = insert(conn, lead_windows, code=estimate, piece=piece['code'], signature=new_signature,
                    backlog=trial['backlog'], lower_days=comparison['skip_lower_days'],
                    upper_days=trial['skip_upper_days'], coverage=comparison['coverage'],
                    evidence=comparison)
    bump_revision(conn, piece['code'])
    updated = update(conn, skip_polish_trials, trial['code'], state='已确认',
                     estimate=estimate, confirmed_at=datetime.now(timezone.utc))
    return updated | {'window': window}
