import test from 'node:test';
import assert from 'node:assert/strict';
import { createCompanyDetails } from './assets/company-details.mjs';

const companies = ['AAA', 'BBB'].map((ticker) => ({
  ticker,
  name: ticker,
  event: { kind: 'estimate', date: '2027-02-01' },
  session: 'unknown',
}));
const quarter = (year, eps) => ({
  fiscalYear: year,
  fiscalQuarter: 1,
  verificationStatus: 'official_verified',
  periodScope: 'quarter',
  currency: 'USD',
  epsBasis: 'GAAP diluted',
  eps_reported: eps,
  revenue_reported: '$50B',
});

function fixture(t, history, loadCompanyHistory = async () => {}) {
  const nodes = {};
  const byId = (id) =>
    (nodes[id] ??= {
      setAttribute() {},
      showModal() {
        this.open = true;
      },
      replaceChildren() {
        this.innerHTML = '';
      },
      querySelector() {
        return { focus() {} };
      },
    });
  const original = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: { getItem: () => null },
  });
  t.after(() => {
    if (original) Object.defineProperty(globalThis, 'localStorage', original);
    else delete globalThis.localStorage;
  });
  const open = createCompanyDetails({
    byId,
    escapeHtml: String,
    sanitizeUrl: () => null,
    loadCompanyHistory,
    getHistory: () => history,
    cards: () => '',
    t: (key) => key,
  });
  open('AAA', companies);
  return nodes;
}

test('drawer uses matching fiscal quarters and never substitutes YoY for missing QoQ', async (t) => {
  const nodes = fixture(t, [quarter(2026, '$3'), quarter(2025, '$2')]);
  await Promise.resolve();
  assert.match(nodes.pane.innerHTML, /50\.0% YoY/);
  assert.doesNotMatch(nodes.pane.innerHTML, /<svg/);
  nodes.drawer.onclick({
    target: { closest: () => ({ dataset: { compare: 'qoq' } }) },
  });
  assert.match(nodes.pane.innerHTML, /— QoQ/);
});

test('drawer excludes unverified history and adjusted EPS from GAAP comparisons', async (t) => {
  const nodes = fixture(t, [
    { ...quarter(2027, '$777'), verificationStatus: 'pending' },
    { ...quarter(2026, '$555'), epsBasis: 'adjusted' },
    quarter(2025, '$2'),
  ]);
  await Promise.resolve();
  assert.doesNotMatch(nodes.pane.innerHTML, /777|555|FY2027/);
  assert.match(nodes.pane.innerHTML, /— YoY/);
  assert.match(nodes.pane.innerHTML, /details.gap/);
});

test('a stale request failure cannot replace the next company and a closed drawer ignores late responses', async (t) => {
  const requests = [];
  const nodes = fixture(
    t,
    [],
    () => new Promise((resolve, reject) => requests.push({ resolve, reject })),
  );
  const next = nodes.dnext.onclick();
  requests[1].resolve();
  await next;
  assert.match(nodes.pane.innerHTML, /<h2>BBB/);
  requests[0].reject(new Error('offline'));
  await Promise.resolve();
  assert.notEqual(nodes.pane.textContent, 'history.loadFailed');
  const previous = nodes.dprev.onclick();
  nodes.drawer.onclose();
  requests[2].resolve();
  await previous;
  assert.equal(nodes.pane.innerHTML, '');
});

test('a failed company load displays an error for that company', async (t) => {
  const nodes = fixture(t, [], async () => {
    throw new Error('offline');
  });
  await Promise.resolve();
  assert.equal(nodes.pane.textContent, 'history.loadFailed');
});
