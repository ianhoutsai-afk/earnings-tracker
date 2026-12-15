import test from "node:test";
import assert from "node:assert/strict";
import { reportRow, boundary, totals, coverage } from "./assets/dashboard.mjs";
import { matchesEarningsWindow } from "./quarterly-history.mjs";
const today = "2026-12-15";
const call = {
  nextEarningsCallDate: today,
  nextEarningsCallSourceUrl: "https://example.org",
};
test("calls never count as releases or replace estimates", () => {
  const rows = [
    reportRow(call, today),
    reportRow({ ...call, reportDate: "2026-12-16", bmo_amc: "AMC" }, today),
  ];
  assert.equal(rows[0].event.date, null);
  assert.equal(rows[1].session, "unknown");
  assert.equal(rows[1].call, today);
  assert.deepEqual(totals(rows, "today", today), {
    count: 0,
    official: 0,
    estimate: 0,
  });
  assert.deepEqual(totals(rows, "week", today), {
    count: 1,
    official: 0,
    estimate: 1,
  });
});
test("rolling windows include today exactly once and exclude upper bound", () => {
  for (const [key, end] of [
    ["week", "2026-12-22"],
    ["month", "2027-01-14"],
  ]) {
    assert.equal(matchesEarningsWindow({ reportDate: end }, key, today), false);
    assert.equal(
      matchesEarningsWindow({ reportDate: today }, key, today),
      true,
    );
  }
  const row = reportRow(
    {
      ticker: "TEST",
      reportDate: "2026-12-21",
      reportDateSource: "official",
      reportDateSourceUrl: "https://example.org",
      bmo_amc: "BMO",
    },
    today,
  );
  assert.equal(totals([row], "saved", today, new Set(["TEST"])).official, 1);
  assert.equal(totals([row], "thisWeek", today).count, 0);
  assert.deepEqual(coverage([row]), {
    dates: 1,
    confirmed: 1,
    sessions: 1,
    verified: 0,
    eps: 0,
    revenue: 0,
  });
});
test("ET boundaries follow DST and cross midnight in Taipei", () => {
  assert.equal(
    boundary("2026-03-06", "BMO").toISOString(),
    "2026-03-06T14:30:00.000Z",
  );
  assert.equal(
    boundary("2026-03-09", "BMO").toISOString(),
    "2026-03-09T13:30:00.000Z",
  );
  assert.equal(
    boundary(today, "AMC").toISOString(),
    "2026-12-15T21:00:00.000Z",
  );
});
test("expired dates and unverified financial values do not inflate coverage", () => {
  const row = reportRow(
    {
      reportDate: "2026-12-14",
      bmo_amc: "AMC",
      latestRecord: { eps_reported: "$3", revenue_reported: "$4B" },
    },
    today,
  );
  assert.deepEqual(coverage([row]), {
    dates: 0,
    confirmed: 0,
    sessions: 0,
    verified: 0,
    eps: 0,
    revenue: 0,
  });
});
