import test from 'node:test';
import assert from 'node:assert/strict';
import { eventWeek, calendarPeriod, groupEvents } from './assets/calendar.mjs';

test('event totals count only the next event for each company in the filtered list', () => {
    const rows = [
        { reportDate: '2026-12-30', reportDateSource: 'third_party_estimate',
          nextEarningsCallDate: '2026-12-31', nextEarningsCallSourceUrl: 'https://investor.example/call' },
        { reportDate: '2026-12-31', reportDateSource: 'official', reportDateSourceUrl: 'https://investor.example/release' },
        { reportDate: '2026-12-28', reportDateSource: 'third_party_estimate' },
        { reportDate: '2027-01-01', reportDateSource: 'third_party_estimate' },
        {},
    ];
    const week = eventWeek(rows, '2026-12-29');
    assert.deepEqual(week.map(day => day.count), [0, 0, 2, 1, 0, 0, 0]);
    assert.equal(week[3].date, '2027-01-01');
    assert.equal(eventWeek(rows.slice(1), '2026-12-29')[2].count, 1);
});

test('week navigation spans the New York DST boundary without repeating a date', () => {
    const first = eventWeek([], '2026-10-30');
    const second = eventWeek([], '2026-10-30', 1);
    assert.equal(first.at(-1).date, '2026-11-05');
    assert.equal(second[0].date, '2026-11-06');
    assert.equal(new Set([...first, ...second].map(day => day.date)).size, 14);
});

test('market weeks run Monday to Sunday across year and DST boundaries', () => {
    const week = calendarPeriod('week', '2027-01-03');
    assert.equal(week.dates[0], '2026-12-28');
    assert.equal(week.dates.at(-1), '2027-01-03');
    assert.equal(week.next, '2027-01-04');
    assert.equal(calendarPeriod('week', week.next).previous, week.dates[0]);
    assert.equal(calendarPeriod('week', '2026-03-08').next, '2026-03-09');
});

test('month navigation handles long months, leap years and Monday padding', () => {
    const jan = calendarPeriod('month', '2028-01-31');
    assert.equal(jan.previous, '2027-12-01');
    const feb = calendarPeriod('month', jan.next);
    assert.equal(feb.dates.length, 29);
    assert.equal(feb.padding, 1);
    assert.equal(feb.dates.at(-1), '2028-02-29');
    assert.equal(feb.next, '2028-03-01');
    assert.equal(calendarPeriod('month', '2027-02-28').dates.length, 28);
});

test('daily groups pin saved tickers before clipping and skip undated rows', () => {
    const date = '2027-01-28';
    const rows = ['C','D','A','B','Z'].map(ticker => ({ticker,event:{date}}));
    const groups = groupEvents([...rows,{ticker:'E',event:{date:null}}], new Set(['Z']));
    assert.equal(groups.size, 1);
    assert.deepEqual(groups.get(date).map(r=>r.ticker), ['Z','A','B','C','D']);
    assert.equal(rows[0].ticker, 'C');
});
