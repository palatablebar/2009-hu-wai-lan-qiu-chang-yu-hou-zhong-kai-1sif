// 二次雨后重开：补测重估 / 沿用原预测 清单与重签
const byId = (id) => document.getElementById(id);
let current;

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
async function request(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '请求无效');
  return data;
}
const num = (value) => value == null ? '—' : Number(value).toLocaleString('zh-CN', {maximumFractionDigits: 2});

function venueCards(plan) {
  const root = byId('reopen-venues');
  root.replaceChildren();
  for (const venue of plan.venues) {
    const card = el('article', undefined, 'venue' + (venue.open ? '' : ' closed'));
    const head = el('div', undefined, 'venue-head');
    head.append(el('b', venue.group), el('span', venue.open ? '开放' : (venue.wet ? '积水撤场' : '锁定')));
    card.append(head);
    card.append(el('p', venue.reason, 'venue-reason'));
    const list = el('ul');
    for (const item of venue.predictions) {
      const li = el('li');
      li.append(el('code', item.ticket), el('span', num(item.prediction) + ' ' + plan.unit),
                el('small', item.basis));
      list.append(li);
    }
    card.append(list);
    root.append(card);
  }
}

function ticketRows(plan) {
  const root = byId('reopen-rows');
  root.replaceChildren();
  for (const row of plan.rows) {
    const tr = el('tr');
    tr.append(el('td', row.ticket), el('td', row.group), el('td', row.status),
              el('td', row.basis), el('td', num(row.prediction)),
              el('td', String(row.units)), el('td', row.reason));
    tr.dataset.basis = row.basis;
    root.append(tr);
  }
}

async function load() {
  const status = byId('reopen-status');
  try {
    const data = await request('/api/reopen/plan');
    current = data;
    const {plan, active, active_closures} = data;
    byId('reopen-cutoff').textContent =
      new Date(plan.cutoff).toLocaleString('zh-CN', {timeZone: 'Asia/Shanghai', hour12: false});
    byId('reopen-summary').textContent =
      `开放 ${plan.allocated} 个区块 · 撤场球场 ${plan.wet_venues.length} · 隔离证据 ${plan.quarantined} 条`;
    byId('reopen-active').textContent = active
      ? `当前重签凭证 ${active.slice(0, 10)}…` : '尚无重签凭证';
    byId('reopen-closures').textContent = Object.keys(active_closures).length
      ? '持久撤场：' + Object.entries(active_closures).map(([g, r]) => `${g}（${r}）`).join('；')
      : '暂无持久撤场球场';
    byId('reopen-late').textContent = '晚到补测：' + plan.late_receipts.join('、');
    byId('reopen-labels').textContent = '截点后确认实绩（不入样）：' +
      (plan.labels_excluded.join('、') || '无');
    venueCards(plan);
    ticketRows(plan);
    byId('reopen-publish').disabled = !plan.allocated;
    status.textContent = '预览已刷新';
  } catch (error) {
    status.textContent = error.message;
  }
}

byId('reopen-refresh').addEventListener('click', load);
byId('reopen-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!current) return;
  const status = byId('reopen-status');
  try {
    const result = await request('/api/reopen/issue', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        fingerprint: current.fingerprint, expected: current.active,
        operator: byId('reopen-operator').value || '值班领班',
      }),
    });
    status.textContent = `重签${result.created ? '成功' : '回读原凭证'} · 凭证 ${result.receipt.sequence}`;
    await load();
  } catch (error) {
    status.textContent = '重签失败，旧版凭证保留：' + error.message;
    await load();
  }
});
load();
