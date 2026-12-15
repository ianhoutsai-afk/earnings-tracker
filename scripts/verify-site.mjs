import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { selectHistory, publicationCounts } from '../quarterly-history.mjs';

const root = process.argv[2] || '_site';
const load = async file => JSON.parse(await readFile(join(root, file), 'utf8'));
const [index, companies, history, status] = await Promise.all(
  ['site-summary.json', 'data.json', 'historical_data.json', 'history_status.json'].map(load));
assert.deepEqual(index.health, publicationCounts(status));
assert.deepEqual(index.companies.map(c => c.ticker), companies.map(c => c.ticker));
for (const [i, company] of index.companies.entries()) {
  const { ticker } = company;
  const detail = await load(`company-history/${ticker}.json`);
  assert.equal(detail.ticker, ticker);
  assert.deepEqual(detail.history, selectHistory(ticker, history[ticker]), ticker);
  for (const key of ['metricsVerifiedQuarterCount', 'reviewedGaps', 'metricReferences', 'status']) {
    assert.deepEqual(detail.status[key], status[ticker][key], ticker);
  }
  for (const key of ['date', 'quarter', 'eps_reported', 'revenue_reported']) {
    assert.equal(company.latestRecord?.[key], detail.history[0]?.[key], ticker);
  }
  assert.equal(company.reportDate, companies[i].reportDate, ticker);
}
console.log(`Verified ${companies.length} company files and summary against the snapshot.`);
