import test from 'node:test';
import assert from 'node:assert/strict';
import { recentChange, shiftLabel } from './assets/date-changes.mjs';
import { createTranslator } from './i18n.mjs';

test('date changes expire even when the browser retains a stale snapshot', () => {
  const row = { event: { date: '2027-01-01' },
    dateChange: { from: '2026-12-31', to: '2027-01-01', seen: '2026-12-15' } };
  assert.equal(recentChange(row, '2026-12-28').delta, 1);
  assert.equal(recentChange(row, '2026-12-29'), null);
  assert.equal(recentChange(row, '2026-12-14'), null);
  assert.equal(recentChange({...row, event: {date: null}}, '2026-12-15'), null);
});

test('earlier and later use calendar days and localized singulars', () => {
  assert.equal(shiftLabel(-1, createTranslator('en')), '1 day earlier');
  assert.equal(shiftLabel(2, createTranslator('zh-TW')), '延後 2 天');
});
