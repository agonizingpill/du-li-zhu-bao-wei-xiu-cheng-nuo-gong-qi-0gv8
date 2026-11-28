import {request} from './api.js';
import {el} from './dom.js';

const STATE_LABELS = {试算中: '试算中', 待确认: '待确认', 已拒绝: '已拒绝', 已确认: '已确认'};

export async function skipPolishTable(root) {
  let section = root.querySelector('.skip-polish');
  if (!section) {
    section = el('section', {class: 'skip-polish', 'aria-label': '省去抛光试算'},
      el('h2', {}, '省去抛光的工期上限比较'),
      el('p', {}, '保留与省去抛光的上限来自同一批样本、同一排队单数，只比较 P80 承诺上限。'));
    root.querySelector('.title').after(section);
  }
  let rows;
  try {
    rows = await request('/skip_polish_trials');
  } catch (error) {
    section.replaceChildren(el('h2', {}, '省去抛光的工期上限比较'), el('p', {class: 'status error'}, error.message));
    return;
  }
  const body = rows.length ? el('div', {class: 'scroll'}, el('table', {},
    el('thead', {}, el('tr', {}, ['试算编号', '饰件', '排队单数', '保留抛光上限', '省去抛光上限', '可早', '状态', '区间凭证']
      .map(label => el('th', {scope: 'col'}, label)))),
    el('tbody', {}, rows.map(row => el('tr', {},
      el('td', {}, row.code),
      el('td', {}, row.piece),
      el('td', {}, String(row.backlog)),
      el('td', {}, row.keep_upper_days == null ? '—' : row.keep_upper_days + ' 天'),
      el('td', {}, row.skip_upper_days == null ? '—' : row.skip_upper_days + ' 天'),
      el('td', {}, row.earlier_days == null ? '—' : row.earlier_days + ' 天'),
      el('td', {}, (STATE_LABELS[row.state] || row.state) + (row.stale ? ' · 工序已变，需重算' : '')),
      el('td', {}, row.estimate || '—'))))))
    : el('p', {}, '尚无试算。');
  section.replaceChildren(el('h2', {}, '省去抛光的工期上限比较'),
    el('p', {}, '保留与省去抛光的上限来自同一批样本、同一排队单数，只比较 P80 承诺上限。'), body);
}
