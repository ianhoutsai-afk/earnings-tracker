const days = (from, to) => (Date.parse(to) - Date.parse(from)) / 86400000;

export function recentChange(row, today) {
  const change = row.dateChange;
  if (!change || row.tickerIdentityStatus || change.to !== row.event.date || change.to < today) return null;
  const age = days(change.seen, today);
  const delta = days(change.from, change.to);
  return age >= 0 && age < 14 && delta ? { ...change, delta } : null;
}

export function shiftLabel(delta, t) {
  const count = Math.abs(delta);
  const key = delta < 0 ? 'earlier' : 'later';
  return t('changes.' + key + (count === 1 ? 'One' : ''), { count });
}

export function renderChanges(panel, rows, t, escape, openDetails) {
  const changed = rows.filter(row => row.change).sort((a, b) =>
    b.change.seen.localeCompare(a.change.seen) || a.ticker.localeCompare(b.ticker));
  panel.hidden = false;
  panel.querySelector('b').textContent = changed.length;
  const list = panel.querySelector('.changes-list');
  list.innerHTML = changed.map(row => {
    const { from, to, seen, wasOfficial, delta } = row.change;
    return `<button type="button" aria-haspopup="dialog" data-symbol="${escape(row.ticker)}">
      <strong>${escape(row.ticker)}</strong>
      <span class="change-dates">
        <span>${escape(from)}<small>${t(wasOfficial ? 'dash.official' : 'dash.estimate')}</small></span>
        <span aria-hidden="true">→</span>
        <span>${escape(to)}<small>${t('dash.' + row.event.kind)}</small></span>
      </span>
      <span class="shift">${shiftLabel(delta, t)}</span>
      <small>${t('changes.seen', { date: escape(seen) })}</small>
    </button>`;
  }).join('');
  if (!changed.length) list.textContent = t('changes.empty');
  list.onclick = event => {
    const button = event.target.closest('button[data-symbol]');
    if (button) openDetails(button.dataset.symbol, changed);
  };
}
