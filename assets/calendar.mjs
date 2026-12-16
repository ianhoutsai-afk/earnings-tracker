import { nextCompanyEvent } from '../quarterly-history.mjs?v=quarterly-status-1';

// The caller supplies a New York calendar date. UTC arithmetic keeps the seven
// date keys consecutive across daylight saving, independent of the viewer.
export function eventWeek(companies, today, offset = 0) {
  const counts = new Map();
  for (const company of companies) {
    const { date } = nextCompanyEvent(company, today);
    if (date) counts.set(date, (counts.get(date) || 0) + 1);
  }

  const cursor = new Date(today + 'T00:00:00Z');
  cursor.setUTCDate(cursor.getUTCDate() + offset * 7);
  return Array.from({ length: 7 }, () => {
    const date = cursor.toISOString().slice(0, 10);
    cursor.setUTCDate(cursor.getUTCDate() + 1);
    return { date, count: counts.get(date) || 0 };
  });
}

// Both views start on Monday. Dates are market date keys, never local instants.
export function calendarPeriod(view, anchor) {
  const start = new Date(anchor + 'T00:00:00Z');
  const month = view === 'month';
  if (month) start.setUTCDate(1);
  else start.setUTCDate(start.getUTCDate() - ((start.getUTCDay() + 6) % 7));
  const shift = (n) => {
    const date = new Date(start);
    if (month) date.setUTCMonth(date.getUTCMonth() + n);
    else date.setUTCDate(date.getUTCDate() + 7 * n);
    return date.toISOString().slice(0, 10);
  };
  const next = shift(1);
  const dates = Array.from(
    { length: (Date.parse(next) - start.getTime()) / 86400000 },
    (_, i) =>
      new Date(start.getTime() + i * 86400000).toISOString().slice(0, 10),
  );
  return {
    dates,
    previous: shift(-1),
    next,
    padding: (start.getUTCDay() + 6) % 7,
  };
}

export function groupEvents(rows, saved) {
  const days = new Map();
  for (const row of rows) {
    if (!row.event.date) continue;
    if (!days.has(row.event.date)) days.set(row.event.date, []);
    days.get(row.event.date).push(row);
  }
  for (const events of days.values()) {
    events.sort(
      (a, b) =>
        Number(saved.has(b.ticker)) - Number(saved.has(a.ticker)) ||
        a.ticker.localeCompare(b.ticker),
    );
  }
  return days;
}
