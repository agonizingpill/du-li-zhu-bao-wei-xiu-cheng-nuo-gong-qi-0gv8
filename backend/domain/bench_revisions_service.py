from datetime import datetime, timezone

from sqlalchemy import select, update as sql_update

from domain.bench_revisions_model import bench_revisions


def current_revision(conn, piece):
    """Return the current operation revision for a piece (0 when never revised)."""
    value = conn.scalar(select(bench_revisions.c.revision).where(bench_revisions.c.piece == piece))
    return int(value or 0)


def bump_revision(conn, piece):
    """Advance the revision even when an operation is added and later reverted.

    The counter is deliberately monotonic, so a trial bound to an older revision
    can never be confirmed just because the operation list happens to look the
    same again.
    """
    now = datetime.now(timezone.utc)
    changed = conn.execute(sql_update(bench_revisions)
                          .where(bench_revisions.c.piece == piece)
                          .values(revision=bench_revisions.c.revision + 1, updated_at=now))
    if changed.rowcount == 0:
        conn.execute(bench_revisions.insert().values(piece=piece, revision=1, updated_at=now))
    return current_revision(conn, piece)
