import test from 'node:test';
import assert from 'node:assert/strict';
import { selectHistory, fiscalQuarterLabel, calendarCountdown, quarterEstimates, nextNvdaEvent, matchesEarningsWindow, quarterSeries, quarterGrowth } from './quarterly-history.mjs';

test('NVDA shows five distinct periods newest first while other companies keep their history', () => {
  const rows = [
    { periodEnd: '2025-04-27', quarter: '2026 Q1' },
    { periodEnd: '2025-07-27', quarter: '2026 Q2' },
    { periodEnd: '2025-10-26', quarter: '2026 Q3' },
    { periodEnd: '2026-01-25', quarter: '2026 Q4' },
    { periodEnd: '2026-04-26', quarter: '2027 Q1' },
    { periodEnd: '2026-07-26', quarter: '2027 Q2' },
  ];
  assert.deepEqual(selectHistory('NVDA', rows).map(row => row.quarter),
    ['2027 Q2', '2027 Q1', '2026 Q4', '2026 Q3', '2026 Q2']);
  assert.equal(rows.length, 6);
  assert.deepEqual(selectHistory('MSFT', rows), selectHistory('NVDA', rows));
  assert.equal(selectHistory('NVDA', [...rows, { ...rows[5] }]).length, 5);
});

test('company fiscal labels do not use the publication year', () => {
  assert.equal(fiscalQuarterLabel({ fiscalYear: 2027, fiscalQuarter: 2, date: '2026-08-26' }), 'FY2027 Q2');
});

test('countdown uses the New York calendar across Asian midnight and DST', () => {
  assert.equal(calendarCountdown('2026-10-22', new Date('2026-10-22T17:00:00Z')), 0);
  assert.equal(calendarCountdown('2026-11-02', new Date('2026-11-01T04:30:00Z')), 1);
});

test('NVDA hides estimates lacking a quarterly basis without affecting other companies', () => {
  const row = { ticker: 'NVDA', eps: '$15.91', revenue: '$253.49B' };
  assert.deepEqual(quarterEstimates(row), { eps: '-', revenue: '-' });
  assert.deepEqual(quarterEstimates({ ...row, ticker: 'MSFT' }), { eps: '-', revenue: '-' });
});

test('an official call is distinct from an estimated release and expires on the US calendar', () => {
  const row = { reportDate: '2026-11-17', reportDateSource: 'third_party_estimate',
    nextEarningsCallDate: '2026-11-17', nextEarningsCallSourceUrl: 'https://investor.nvidia.com/official' };
  assert.equal(nextNvdaEvent(row, '2026-10-22').kind, 'call');
  assert.deepEqual(nextNvdaEvent(row, '2026-11-18'), { date: null, kind: 'unannounced', url: null });
});

test('all companies now use the same five-quarter window and leave source arrays intact', () => {
  const rows=Array.from({length:6},(_,i)=>({date:`2026-0${i+1}-15`,quarter:`legacy-${i}`}));
  for(const ticker of ['AAPL','JPM','ACN','GOOGL','NEW']) {
    const result=selectHistory(ticker,rows);
    assert.equal(result.length,5);
    assert.equal(result[0].date,'2026-06-15');
    assert.equal(rows.length,6);
  }
});

test('legacy FY and legacy dates never masquerade as verified Q4 and release dates', () => {
  assert.equal(fiscalQuarterLabel({quarter:'2025 FY'}),null);
  assert.equal(fiscalQuarterLabel({quarter:'2026 Q2',verificationStatus:'legacy_unverified'}),null);
});

test('unscoped estimates are suppressed for every company', () => {
  assert.deepEqual(quarterEstimates({ticker:'AAPL',eps:'$9.57',revenue:'$451.44B'}),{eps:'-',revenue:'-'});
});

test('repeated unverified labels cannot delete a distinct stored period',()=>{
  assert.equal(selectHistory('JBL',[{date:'2026-01-10',quarter:'2026 Q1'},{date:'2026-04-10',quarter:'2026 Q1'}]).length,2);
});

test('five verified periods cannot be displaced by an uncertain later legacy date',()=>{
 const rows=Array.from({length:5},(_,i)=>({date:`2026-0${i+1}-15`,periodEnd:`2026-0${i+1}-01`,periodScope:'quarter',verificationStatus:'official_verified'}));
 rows.push({date:'2026-06-15',quarter:'legacy pending'});
 assert.ok(selectHistory('ABC',rows).every(r=>r.verificationStatus==='official_verified'));
});

test('calendar week ends on Sunday and releases use verified dates', () => {
  const company = { reportDate: '2026-11-30', latestVerifiedReleaseDate: '2026-11-23' };
  assert.equal(matchesEarningsWindow(company, 'thisWeek', '2026-11-29'), false);
  assert.equal(matchesEarningsWindow(company, 'thisWeek', '2026-11-30'), true);
  assert.equal(matchesEarningsWindow(company, 'published', '2026-11-29'), true);
  assert.equal(matchesEarningsWindow(company, 'published', '2026-11-30'), false);
  assert.equal(matchesEarningsWindow({ reportDate: '2026-11-29' }, 'published', '2026-11-29'), false);
});

test('quarterly growth matches fiscal periods and omits missing or nonpositive bases', () => {
  const fiscalRow = (fiscalYear, fiscalQuarter, revenue) => ({
    fiscalYear, fiscalQuarter, verificationStatus: 'official_verified',
    periodScope: 'quarter', currency: 'USD', revenue_reported: revenue,
  });
  const rows = [
    fiscalRow(2026, 1, '$3.00B'),
    fiscalRow(2025, 4, '$2.40B'),
    fiscalRow(2025, 1, '$1.50B'),
    fiscalRow(2025, 3, '$2.00B'),
  ];
  const series = quarterSeries(rows, 'revenue');
  assert.deepEqual(quarterGrowth(series), { qoq: 0.25, yoy: 1 });
  assert.equal(quarterGrowth(series.filter(row => row.label !== 'FY2025 Q4')).qoq, null);
  const loss = quarterSeries([fiscalRow(2025, 4, '$0.00'), rows[0]], 'revenue');
  assert.equal(quarterGrowth(loss).qoq, null);
  const annotated = [{ ...rows[0], metricNote: { en: 'Pre-split data' } }, ...rows.slice(1)];
  assert.deepEqual(quarterGrowth(quarterSeries(annotated, 'revenue')), { qoq: null, yoy: null });
});

test('reference EPS is separate from the GAAP series and requires the reviewed filing', async () => {
  const {displayReference, quarterlyMetrics} = await import('./quarterly-history.mjs');
  const row = {periodEnd:'2025-12-31', accessionNumber:'abc', currency:'USD',
    fiscalYear:2025, fiscalQuarter:4, verificationStatus:'official_verified',
    periodScope:'quarter', eps_reported:'-', revenue_reported:'$1B'};
  const ref = {ticker:'BRK-B', periodEnd:row.periodEnd, accessionNumber:'abc',
    basis:'basicB', eps:8.9, sourceUrl:'https://www.sec.gov/Archives/edgar/data/1067983/example.htm'};
  assert.equal(displayReference('BRK-B', row, ref).eps, '$8.90');
  assert.equal(quarterlyMetrics(row).eps, '-');
  assert.equal(quarterSeries([row], 'eps')[0].value, null);
  for (const change of [{accessionNumber:'new'}, {periodEnd:'2026-03-31'},
    {currency:'EUR'}, {eps_reported:'$0.00'}, {verificationStatus:'legacy'}]) {
    assert.equal(displayReference('BRK-B', {...row, ...change}, ref), null);
  }
  assert.equal(displayReference('OTHER', row, ref), null);
  assert.equal(displayReference('BRK-B', row, {...ref, basis:'adjusted'}), null);
});

test('scenarios and merger periods never provide a single quarterly EPS', async () => {
  const {displayReference} = await import('./quarterly-history.mjs');
  const row = {periodEnd:'2025-09-30', accessionNumber:'abc', currency:'USD',
    verificationStatus:'official_verified', periodScope:'quarter', eps_reported:'-', revenue_reported:'-'};
  const ref = {ticker:'PSKY', periodEnd:row.periodEnd, accessionNumber:'abc',
    sourceUrl:'https://www.sec.gov/Archives/edgar/data/2041610/example.htm',
    basis:'splitPeriod', predecessor:{eps:-0.36, revenue:2581000000},
    successor:{eps:-0.01, revenue:4121000000}, proFormaRevenue:6714000000};
  const split = displayReference('PSKY', row, ref);
  assert.equal(split.eps, undefined);
  assert.equal(split.revenue, '$6.714B');
  assert.equal(split.periods[1].eps, '-$0.01');
  const scenario = displayReference('FE', row, {...ref, ticker:'FE', basis:'scenario', outcomes:[-0.09,-0.08]});
  assert.deepEqual(scenario.outcomes, ['-$0.09','-$0.08']);
  assert.equal(scenario.eps, undefined);
});

test('partial scans do not inflate missing figures or hide reviewed disclosures', async () => {
  const {publicationCounts} = await import('./quarterly-history.mjs');
  const info = {officialQuarterCount:5, metricsVerifiedQuarterCount:5, parseStatus:'partial'};
  assert.deepEqual(publicationCounts({
    ABC:info, FE:{...info,metricsVerifiedQuarterCount:4,reviewedGaps:{'2025-12-31':'precision'}},
    DEF:{...info,parseStatus:'not_completed',status:'official_source_failed'},
  }), {verified:15, complete:2, pending:1, partial:2, limited:1, failed:1});
});
