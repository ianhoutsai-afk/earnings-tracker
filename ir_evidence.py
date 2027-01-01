"""Retain last verified IR observations separately from current confirmations."""

import json
from datetime import date
import os

from ir_discovery import allowed, trusted
from ir_fallback import approved, hosts_for

MAX_AGE_DAYS = 7
TEMPORARY = {
    "403",
    "429",
    "deferred_429",
    "408",
    "500",
    "502",
    "503",
    "504",
    "ConnectionError",
    "Timeout",
    "ConnectTimeout",
    "ReadTimeout",
    "ChunkedEncodingError",
    "render_http_403",
    "render_http_429",
    "render_TimeoutError",
}
SCHEMA = 1


def valid(ticker, issuer, item, today):
    if not isinstance(item, dict) or issuer.get("identity") != "mapped":
        return False
    if item.get("cik") != issuer["cik"] or item.get("primary") != issuer["ir"]:
        return False
    if item.get("bmo_amc") not in (None, "BMO", "AMC"):
        return False
    try:
        observed = date.fromisoformat(item["observedOn"])
        release = date.fromisoformat(item["date"])
        url = item["sourceUrl"]
        origin = item.get("via")
        if not isinstance(url, str) or (
            origin is not None and not isinstance(origin, str)
        ):
            return False
        if not (
            0 <= (today - observed).days <= MAX_AGE_DAYS
            and today <= release
            and (release - observed).days <= 180
        ):
            return False
        if origin and not allowed(origin, trusted(issuer)):
            return origin in approved(ticker, issuer) and allowed(
                url, hosts_for(origin)
            )
        return allowed(url, trusted(issuer))
    except (ValueError, KeyError, TypeError):
        return False


def restore(path, registry, today):
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    if (
        not isinstance(data, dict)
        or data.get("version") != SCHEMA
        or not isinstance(data.get("rows"), dict)
    ):
        return {}
    return {
        t: r
        for t, r in data["rows"].items()
        if t in registry and valid(t, registry[t], r, today)
    }


def store(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(dict(version=SCHEMA, rows=rows), sort_keys=True))
    temp.replace(path)


def outage(prior, scans):
    """A successful reread or explicit deletion overrides an older retrieval failure."""
    for url in dict.fromkeys([prior["sourceUrl"], prior.get("via"), prior["primary"]]):
        if not url:
            continue
        codes = {r.get("pages", {}).get(url) for r in scans} - {None}
        if codes:
            return sorted(codes)[0] if codes <= TEMPORARY else None
    return None


def reconcile(registry, automatic, reviewed, prior, today, combine):
    if registry.keys() != automatic.keys() or not reviewed.keys() <= registry.keys():
        raise ValueError("Incomplete IR snapshot")
    state = {}
    rows = {}
    for t, v in registry.items():
        scans = (automatic[t], reviewed.get(t, {}))
        old = prior.get(t)
        if old and not valid(t, v, old, today):
            old = None
        row = combine(v, *scans, dict(status="not_configured"), old)
        rows[t] = row
        if row["status"] == "confirmed":
            scan = scans[0] if row["origin"] == "automatic" else scans[1]
            event = scan["candidates"][0]
            url = event["sourceUrl"]
            via = event.get("feedUrl") or scan.get("fallbackOrigins", {}).get(url)
            evidence = dict(
                cik=v["cik"],
                primary=v["ir"],
                date=row["date"],
                sourceUrl=url,
                via=via,
                method=event.get("method"),
                period=row.get("period"),
                bmo_amc=row.get("bmo_amc"),
                observedOn=today.isoformat(),
                runId=os.getenv("GITHUB_RUN_ID"),
                evidenceHash=event.get("evidenceHash"),
            )
            if (
                valid(t, v, evidence, today)
                and scan.get("pages", {}).get(event.get("feedUrl", url)) == "200"
            ):
                state[t] = evidence
                row["evidence"] = evidence
        elif old and row["status"] in ("unavailable", "no_match"):
            reason = outage(old, scans)
            if reason:
                state[t] = old
                row.update(status="cached", lastKnown=old, blockedBy=reason)
    return rows, state
