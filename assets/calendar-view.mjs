import { groupEvents } from './calendar.mjs?v=views1';

function element(tag, className, text) {
  const el = document.createElement(tag);
  el.className = className;
  if (text != null) el.textContent = text;
  return el;
}

export function renderCalendar(
  container,
  { period, rows, saved, today, language, t, view },
) {
  const { dates, padding } = period;
  const month = view === 'month';
  const events = groupEvents(rows, saved);
  const format = (options) =>
    new Intl.DateTimeFormat(language, { ...options, timeZone: 'UTC' });
  const weekday = format({ weekday: 'short' });
  const full = format({ dateStyle: 'full' });
  const first = new Date(dates[0]);
  const title = month
    ? format({ month: 'long', year: 'numeric' }).format(first)
    : format({ month: 'short', day: 'numeric', year: 'numeric' }).formatRange(
        first,
        new Date(dates.at(-1)),
      );
  document.getElementById('period-title').textContent = title;
  document.getElementById('period-prev').disabled = dates[0] <= today;
  const grid = element('div', 'period-grid ' + view + '-grid');
  for (let i = 0; i < 7; i++) {
    grid.append(
      element(
        'div',
        'weekday',
        weekday.format(new Date(dates[(7 - padding + i) % 7])),
      ),
    );
  }
  for (let i = 0; i < padding; i++) grid.append(element('div', 'blank-day'));
  for (const date of dates) {
    const items = events.get(date) || [];
    const day = element('section', 'period-day');
    day.setAttribute('aria-label', full.format(new Date(date)));
    if (date === today) day.setAttribute('aria-current', 'date');
    if (!items.length) day.classList.add('no-events');
    const header = element(items.length ? 'button' : 'div', 'day-label');
    header.append(
      element('b', '', Number(date.slice(-2))),
      element(
        'span',
        'mobile-weekday',
        month
          ? weekday.format(new Date(date))
          : format({ month: 'short', weekday: 'short' }).format(new Date(date)),
      ),
    );
    if (items.length) {
      header.dataset.day = date;
      const count = t(items.length === 1 ? 'week.one' : 'week.count', {
        count: items.length,
      });
      header.setAttribute(
        'aria-label',
        full.format(new Date(date)) + ' · ' + count,
      );
      header.append(element('span', 'day-total', items.length));
    }
    day.append(header);
    const visible = month ? items.slice(0, 4) : items;
    for (const session of ['BMO', 'AMC', 'unknown']) {
      const group = visible.filter((row) => row.session === session);
      if (!group.length) continue;
      const block = element('div', 'session-block session-' + session);
      if (!month) block.append(element('h3', '', t('dash.' + session)));
      for (const row of group) {
        const { ticker, event, name } = row;
        const button = element('button', 'release ' + event.kind);
        button.dataset.day = date;
        button.dataset.company = ticker;
        button.setAttribute('aria-haspopup', 'dialog');
        const label = [
          ticker,
          name,
          t('dash.' + session),
          t('dash.' + event.kind),
        ].join(' · ');
        button.title = label;
        button.setAttribute(
          'aria-label',
          (saved.has(ticker) ? '★ ' : '') + label,
        );
        if (saved.has(ticker))
          button.append(element('span', 'saved-mark', '★'));
        button.append(element('b', '', ticker));
        if (month)
          button.append(
            element('small', '', session === 'unknown' ? '—' : session),
          );
        block.append(button);
      }
      day.append(block);
    }
    if (items.length > visible.length) {
      const more = element(
        'button',
        'day-more',
        t('views.more', { count: items.length - visible.length }),
      );
      more.dataset.day = date;
      day.append(more);
    }
    grid.append(day);
  }
  container.replaceChildren(grid);
  if (!rows.length)
    container.prepend(element('p', 'period-empty', t('views.empty')));
}
