"""Paired automatic scans, then a separate diagnostic of the previous misses."""

from collections import Counter
import json
from pathlib import Path
from urllib.parse import urldefrag, urlsplit
from ir_scan import TODAY, scan_sources, run, read
from ir_discovery import allowed, trusted
from ir_pdf import calendar_text
from official_events import parse_expected_release

MISSES = "C JPM STT WY NOC T CAG BIIB CHTR COF REGN PKG USB NFLX RF".split()


def recheck(sources, rows):
    known = json.loads(Path("ir_reviewed.json").read_text())
    urls = {
        t: urldefrag(known[t]["sourceUrl"])[0]
        for t in MISSES
        if known[t]["cik"] == sources[t]["cik"]
        and known[t]["date"] >= TODAY.isoformat()
    }
    run(urls.values())
    checks = {}
    for t, u in urls.items():
        page = read(u)
        state = page["status"]
        event = None
        if state == "200":
            if not allowed(page["final"], trusted(sources[t]) | {urlsplit(u).hostname}):
                state = "redirect"
            else:
                try:
                    txt = (
                        calendar_text(page["text"])
                        if page.get("kind") == "pdf"
                        else page["text"]
                    )
                    event = parse_expected_release(txt, TODAY, reject_conflicts=True)
                    state = "parsed" if event else "no_explicit_match"
                except ValueError:
                    state = "uncertain"
        checks[t] = dict(
            url=u,
            discovered=u in rows[t]["pages"],
            direct=state,
            event=event,
            automatic=rows[t]["status"],
        )
    return checks


def main():
    sources = json.loads(Path("ir_sources.json").read_text())
    out = Path(".sec_cache/audit-round2")
    out.mkdir(parents=True, exist_ok=True)
    for name, extended in [("static", False), ("extended", True)]:
        rows = scan_sources(sources, {}, TODAY, extended=extended, browser=extended)
        assert set(rows) == set(sources)
        (out / f"{name}.json").write_text(json.dumps(rows, indent=2))
        print(name, TODAY, len(rows), Counter(r["status"] for r in rows.values()))
        print(
            Counter((m["kind"], m["status"]) for r in rows.values() for m in r["media"])
        )
        if not extended:
            before = rows
    print(
        "Changes",
        Counter(
            (before[t]["status"], r["status"])
            for t, r in rows.items()
            if r["status"] != before[t]["status"]
        ),
    )
    (out / "recheck.json").write_text(
        json.dumps(dict(day=TODAY.isoformat(), checks=recheck(sources, rows)), indent=2)
    )


if __name__ == "__main__":
    main()
