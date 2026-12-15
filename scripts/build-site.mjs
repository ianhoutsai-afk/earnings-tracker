import { cp, mkdir, readFile, writeFile, copyFile } from 'node:fs/promises';
import { join } from 'node:path';
import { selectHistory, publicationCounts } from '../quarterly-history.mjs';

const [root = '.', output = '_site'] = process.argv.slice(2);
const readJson = async name => JSON.parse(await readFile(join(root, name), 'utf8'));
const writeJson = async (name, value) => {
  const file = join(output, name);
  const content = JSON.stringify(value);
  const prior = await readFile(file, 'utf8').catch(error => {
    if (error.code !== 'ENOENT') throw error;
  });
  if (content !== prior) await writeFile(file, content);
};

const [companies, history, status, mapping] = await Promise.all(
  ['data.json', 'historical_data.json', 'history_status.json', 'sp500_mapping.json'].map(readJson)
);

await mkdir(join(output, 'company-history'), { recursive: true });
const summarized = await Promise.all(companies.map(async company => {
  const { ticker } = company;
  if (!/^[A-Z0-9.-]+$/.test(ticker)) throw new Error(`Invalid ticker: ${ticker}`);
  const selected = selectHistory(ticker, history[ticker]);
  // Operational timestamps stay in history_status.json. Only expose display fields.
  const {reviewedGaps, metricReferences, reviewStatus, coverageStatus, parseStatus, status: state, reason} = status[ticker];
  const display = {metricsVerifiedQuarterCount: status[ticker].metricsVerifiedQuarterCount, reviewedGaps, metricReferences, reviewStatus, coverageStatus, parseStatus, status: state, reason};
  await writeJson(`company-history/${ticker}.json`, { ticker, history: selected, status: display });
  const latest = selected[0];
  const latestRecord = latest && Object.fromEntries([
    'date', 'quarter', 'verificationStatus', 'periodScope', 'fiscalYear',
    'fiscalQuarter', 'currency', 'epsBasis', 'eps_reported', 'revenue_reported',
  ].map(key => [key, latest[key]]));
  const reference = status[ticker]?.metricReferences?.[latest?.periodEnd];
  if (reference) Object.assign(latestRecord, {periodEnd: latest.periodEnd, accessionNumber: latest.accessionNumber});
  return {
    ...company,
    officialCheckedAt: status[ticker].officialCheckedAt,
    ...(reference ? {latestReference: reference} : {}),
    sector: mapping[ticker]?.sector || null,
    latestRecord: latestRecord || null,
    latestVerifiedReleaseDate: selected.find(row => row.verificationStatus === 'official_verified')?.date || null,
  };
}));

const health = publicationCounts(status);
await writeJson('site-summary.json', { companies: summarized, health });
if (process.argv.includes('--data-only')) process.exit(0);
for (const name of ['data.json', 'historical_data.json', 'history_status.json', 'official_scan_state.json', 'quarterly-history.mjs', 'i18n.mjs']) {
  await copyFile(join(root, name), join(output, name));
}

await cp(join(root, 'assets'), join(output, 'assets'), { recursive: true });
const html = await readFile(join(root, 'index.html'), 'utf8');
const sourceStyles = /<!-- tailwind-source -->[\s\S]*?<!-- \/tailwind-source -->/;
if (!sourceStyles.test(html)) throw new Error('Tailwind source block missing');
await writeFile(join(output, 'index.html'), html.replace(sourceStyles, '<link rel="stylesheet" href="./tracker.css">'));
