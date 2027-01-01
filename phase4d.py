"""Read-only daily release audit. Store diagnostic snapshots outside the public site."""

import ir_evidence
import csv
import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import date
from lxml import etree
from ir_scan import TODAY, scan_sources
from ir_discovery import allowed, trusted
from release_dates import documents, resolve, paced_sec

OUT = Path(".sec_cache/phase4d")
SOURCES = json.loads(Path("ir_sources.json").read_text())
REVIEWS = json.loads(Path("ir_reviewed.json").read_text())


def save(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / (name + ".json")
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    temp.replace(target)


def load(name):
    return json.loads((OUT / (name + ".json")).read_text())


def pack(rows):
    return dict(day=TODAY.isoformat(), rows=rows)


def inspect_sec(cik, get, today):
    checked = []

    def collect():
        for url, body in documents(cik, today, get):
            checked.append(url)
            yield url, body

    try:
        status, event = resolve(collect(), today)
        return dict(status=status, event=event, documents=len(checked))
    except (
        OSError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        etree.LxmlError,
    ) as error:
        return dict(status="failed", error=type(error).__name__, documents=len(checked))


def sec():
    ciks = sorted({v["cik"] for v in SOURCES.values()})
    email = os.getenv("SEC_CONTACT_EMAIL", "").strip()
    if "@" not in email or email.lower().endswith("@example.com"):
        rows = {c: dict(status="not_configured") for c in ciks}
        print("::warning::SEC verification skipped. No valid contact configured.")
    else:
        get = paced_sec(Path("."))
        with ThreadPoolExecutor(max_workers=4) as pool:
            rows = dict(zip(ciks, pool.map(lambda c: inspect_sec(c, get, TODAY), ciks)))
    save("sec", pack(rows))
    print("SEC", Counter(r["status"] for r in rows.values()), flush=True)


def history():
    # Retain last verified URLs through a transient outage, never the date itself
    # as current evidence. Newer verified observations supersede older ones.
    snapshots = [
        load(n) for n in ("combined", "previous") if (OUT / (n + ".json")).exists()
    ]
    rows = {}
    for snapshot in sorted(snapshots, key=lambda x: x["day"]):
        if date.fromisoformat(snapshot["day"]) >= TODAY:
            continue
        for t, r in snapshot["rows"].items():
            if r.get("status") == "confirmed":
                rows[t] = dict(r, observedOn=r.get("observedOn", snapshot["day"]))
    return {
        t: r
        for t, r in rows.items()
        if t in SOURCES
        and r.get("cik") == SOURCES[t]["cik"]
        and r.get("status") == "confirmed"
        and r.get("date", "") >= TODAY.isoformat()
    }


def ir():
    registry = json.loads(json.dumps(SOURCES))
    state_file = OUT.parent / "ir-evidence" / "state.json"
    cached = ir_evidence.restore(state_file, registry, TODAY)
    previous = history()
    if previous:
        save(
            "previous",
            dict(day=max(r["observedOn"] for r in previous.values()), rows=previous),
        )
    timing = {"automatic": {}, "reviewed": {}}
    rows = scan_sources(registry, {}, TODAY, browser=True, metrics=timing["automatic"])
    save("automatic", pack(rows))
    active = {
        t: registry[t]
        for t, r in REVIEWS.items()
        if r["date"] >= TODAY.isoformat() and r["cik"] == registry[t]["cik"]
    }
    # Never promote a pinned date or an excerpt hash. Parse the fetched text again.
    hints = {
        t: {k: r[k] for k in ("date", "cik", "sourceUrl")}
        for t, r in REVIEWS.items()
        if t in active
    }
    for t, r in {**previous, **cached}.items():
        url = r.get("sourceUrl") or ""
        if allowed(url, trusted(registry[t])):
            active[t] = registry[t]
            active[t].setdefault("entrypoints", {})["tracked"] = url
    reviewed = scan_sources(
        active, hints, TODAY, browser=True, metrics=timing["reviewed"]
    )
    save("timing", pack(timing))
    save("reviewed", pack(reviewed))
    evidence, state = ir_evidence.reconcile(
        SOURCES, rows, reviewed, cached, TODAY, combine
    )
    save("evidence", pack(evidence))
    ir_evidence.store(state_file, state)
    print("IR evidence", Counter(r["status"] for r in evidence.values()))


def combine(v, auto, review, secrow, prior=None):
    result = dict(
        cik=v["cik"],
        status="no_match",
        date=None,
        sourceUrl=None,
        bmo_amc=None,
        change=None,
    )
    if v["identity"] != "mapped":
        return dict(result, status="identity_review")
    evidence = []
    for row in (auto, review, secrow):
        state = row.get("status")
        if state in ("conflict", "uncertain", "review_required"):
            return dict(result, status=state, change="review_required")
        if state == "confirmed":
            evidence.extend(row.get("candidates") or [row["event"]])
    if not evidence:
        return dict(
            result,
            status=(
                "unavailable"
                if auto["status"] == "unavailable"
                and secrow["status"] in ("failed", "not_configured")
                else "no_match"
            ),
            change="not_reconfirmed" if prior else None,
        )
    if len({e["date"] for e in evidence}) > 1:
        return dict(result, status="conflict", change="review_required")
    chosen = evidence[0]
    times = {e.get("bmo_amc") for e in evidence} - {None}
    change = None
    if prior and prior["date"] != chosen["date"]:
        change = (
            "same_period_date_changed"
            if prior.get("period") and prior["period"] == chosen.get("period")
            else "date_difference_review"
        )
    origin = (
        "automatic"
        if auto["status"] == "confirmed"
        else "tracked" if review.get("status") == "confirmed" else "sec"
    )
    return dict(
        result,
        status="confirmed",
        date=chosen["date"],
        sourceUrl=chosen["sourceUrl"],
        period=chosen.get("period"),
        bmo_amc=next(iter(times)) if len(times) == 1 else None,
        change=change,
        origin=origin,
    )


def report():
    a, b, c = [load(k) for k in ("automatic", "reviewed", "sec")]
    if {x["day"] for x in (a, b, c)} != {TODAY.isoformat()} or a[
        "rows"
    ].keys() != SOURCES.keys():
        raise ValueError("Mismatched day or coverage")
    prior = history()
    rows = {}
    for t, v in SOURCES.items():
        auto = a["rows"][t]
        tracked = b["rows"].get(t, {})
        filing = c["rows"][v["cik"]]
        prev = prior.get(t) or REVIEWS.get(t)
        if prev and (prev.get("cik") != v["cik"] or prev["date"] < a["day"]):
            prev = None
        row = combine(v, auto, tracked, filing, prev)
        row.update(
            ir=auto["status"],
            recheck=tracked.get("status"),
            sec=filing["status"],
            previous=(prev or {}).get("date"),
            secUrl=(filing.get("event") or {}).get("sourceUrl"),
        )
        rows[t] = row
    save("combined", pack(rows))
    save("combined-" + TODAY.isoformat(), pack(rows))
    with (OUT / "comparison.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(
            f,
            [
                "ticker",
                "cik",
                "ir",
                "recheck",
                "sec",
                "status",
                "date",
                "bmo_amc",
                "period",
                "origin",
                "sourceUrl",
                "secUrl",
                "previous",
                "change",
            ],
            lineterminator="\n",
        )
        w.writeheader()
        for t in sorted(rows):
            w.writerow(dict(rows[t], ticker=t))
    print(
        Counter(r["status"] for r in rows.values()),
        Counter(r.get("origin") for r in rows.values()),
    )


if __name__ == "__main__":
    {"ir": ir, "sec": sec, "report": report}[sys.argv[1]]()
