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
