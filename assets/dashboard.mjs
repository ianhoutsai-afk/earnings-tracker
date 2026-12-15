import {
  nextCompanyEvent,
  quarterlyMetrics,
  matchesEarningsWindow,
} from "../quarterly-history.mjs?v=phase1";

export function reportRow(company, today) {
  // Calls are supplemental. They never replace a release, even an estimate.
  const row = { ...company, nextEarningsCallDate: null };
  const event = nextCompanyEvent(row, today);
  const timing =
    event.kind === "official" ? String(company.bmo_amc).toUpperCase() : "";
  const session = ["BMO", "AMC"].includes(timing) ? timing : "unknown";
  return {
    ...row,
    event,
    session,
    call:
      company.nextEarningsCallDate >= today && company.nextEarningsCallSourceUrl
        ? company.nextEarningsCallDate
        : null,
  };
}

export function totals(rows, key, today, saved) {
  const matches = rows.filter((row) =>
    key === "saved"
      ? saved.has(row.ticker) && matchesEarningsWindow(row, "week", today)
      : matchesEarningsWindow(row, key, today),
  );
  return split(matches);
}

export function split(rows) {
  const official = rows.filter((row) => row.event.kind === "official").length;
  return { count: rows.length, official, estimate: rows.length - official };
}

// Convert a regular-session boundary, never an inferred release timestamp.
// At 17:00 UTC New York is on the same date, including DST transition days.
export function boundary(date, session) {
  const noon = new Date(date + "T17:00:00Z");
  const hour = Number(
    new Intl.DateTimeFormat("en-US", {
      timeZone: "America/New_York",
      hour: "numeric",
      hourCycle: "h23",
    }).format(noon),
  );
  return new Date(
    noon.getTime() + ((session === "BMO" ? 9.5 : 16) - hour) * 3600000,
  );
}

export function coverage(rows) {
  const count = (predicate) => rows.filter(predicate).length;
  return {
    dates: count((row) => row.event.date),
    confirmed: count((row) => row.event.kind === "official"),
    sessions: count((row) => row.session !== "unknown"),
    verified: count(
      (row) => row.latestRecord?.verificationStatus === "official_verified",
    ),
    eps: count((row) => quarterlyMetrics(row.latestRecord || {}).eps !== "-"),
    revenue: count(
      (row) => quarterlyMetrics(row.latestRecord || {}).revenue !== "-",
    ),
  };
}

export const zones = {
  auto: "auto",
  "Asia/Taipei": "taipei",
  "Asia/Hong_Kong": "hk",
  "Asia/Macau": "macau",
  "Asia/Singapore": "sg",
  "Asia/Tokyo": "tokyo",
  "America/New_York": "ny",
};

export function localClock(locale, zone) {
  return new Intl.DateTimeFormat(locale, {
    timeZone: zone === "auto" ? undefined : zone,
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZoneName: "shortOffset",
  });
}
