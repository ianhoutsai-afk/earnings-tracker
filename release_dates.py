"""Once per New York day, check upcoming results independently of historical metrics."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import gzip
import os
import hashlib
import json
from pathlib import Path
import re
import threading
import time
from zoneinfo import ZoneInfo

from lxml import html
import requests

from official_events import parse_expected_release
from official_sync import _base, _exhibit_links, _filings, fetch_sec
from verified_history import write_json_bundle

# Reviewed issuer news releases outside EDGAR. Never fetch arbitrary snapshot URLs.
NEWS = {
    "CAG": (
        "2027-01-06",
        "https://www.conagrabrands.com/news-room/news-conagra-brands-to-release-fiscal-2027-second-quarter-earnings-on-january-6-2027-prn-122975",
    ),
}


def fetch_news(url):
    response = requests.get(url, timeout=15, allow_redirects=False)
    if response.status_code != 200:
        raise OSError("Issuer news unavailable")
    return response.content


def paced_sec(root):
    email = os.getenv("SEC_CONTACT_EMAIL", "").strip()
    if "@" not in email or email.lower().endswith("@example.com"):
        raise RuntimeError("SEC contact not configured. No remote check performed.")
    lock = threading.Lock()
    last = 0
    cache = root / ".sec_cache/official"
    cache.mkdir(parents=True, exist_ok=True)

    def get(url):
        nonlocal last
        path = cache / (hashlib.sha256(url.encode()).hexdigest() + ".body")
        archive = "/Archives/" in url
        if archive and path.exists():
            return gzip.decompress(path.read_bytes())
        with lock:
            time.sleep(max(0, last + 0.2 - time.monotonic()))
            last = time.monotonic()
        body = fetch_sec(url)
        if archive:
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(gzip.compress(body, compresslevel=1))
            tmp.replace(path)
        return body

    return get


def documents(cik, today, get):
    source = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik}.json"))
    if str(source["cik"]).zfill(10) != cik or not source["filings"]["recent"]["form"]:
        raise ValueError("Unexpected issuer")
    for row in _filings(source, today):
        if row["form"].removesuffix("/A") not in ("8-K", "6-K"):
            continue
        if date.fromisoformat(row["filingDate"]) < today - timedelta(days=60):
            continue
        if (
            row["form"].startswith("8-K")
            and row["items"]
            and not re.search(r"2\.02|7\.01|8\.01", row["items"])
        ):
            continue
        base = _base(cik, row)
        url = base + row["primaryDocument"]
        primary = get(url)
        yield url, primary
        for link in _exhibit_links(primary, base):
            if link != url and not link.lower().endswith((".pdf", ".jpg", ".png")):
                yield link, get(link)


def resolve(docs, today):
    evidence = []
    for url, body in docs:
        text = " ".join(html.fromstring(body).text_content().split())
        if re.search(
            r"(?i)\b(?:postpone\w*|reschedul\w*|cancel\w*|delay\w*)\b.{0,90}\b(?:earnings|financial results)\b|\b(?:earnings|financial results)\b.{0,60}\b(?:postponed|rescheduled|cancelled|delayed)\b",
            text,
        ):
            return "uncertain", None
        try:
            event = parse_expected_release(
                body, today, reject_conflicts=True, include_period=True
            )
        except ValueError:
            return "conflict", None
        if event:
            evidence.append(dict(event, sourceUrl=url))
    if not evidence:
        return "not_found", None
    if len({e["date"] for e in evidence}) != 1:
        return "conflict", None
    times = {e["bmo_amc"] for e in evidence if e["bmo_amc"]}
    chosen = next((e for e in evidence if e["bmo_amc"]), evidence[0])
    return "confirmed", dict(
        chosen, bmo_amc=next(iter(times)) if len(times) == 1 else None
    )


def refresh(rows, mapping, today, get, news=fetch_news, ir=None):
    day = today.isoformat()
    groups = defaultdict(list)
    for row in rows:
        if row.get("releaseCheckedOn") == day:
            continue
        cik = str(mapping.get(row["ticker"], {}).get("cik") or "")
        groups[cik.zfill(10) if re.fullmatch(r"\d{1,10}", cik) else ""].append(row)

    def inspect(cik):
        if not cik:
            return "missing_mapping", None

        def sources():
            yield from documents(cik, today, get)
            for row in groups[cik]:
                item = NEWS.get(row["ticker"])
                if ir is None and item and item[0] >= day:
                    yield item[1], news(item[1])

        try:
            try:
                state, event = resolve(sources(), today)
            except (OSError, ValueError, KeyError, TypeError, html.etree.LxmlError):
                state, event = "failed", None
            if ir is None or state in ("uncertain", "conflict"):
                return state, event
            events = [event] if event else []
            for row in groups[cik]:
                result = ir.get(row["ticker"], {})
                if result.get("status") in ("conflict", "uncertain", "review_required"):
                    return "uncertain", None
                if result.get("status") == "confirmed":
                    events.extend(result["candidates"])
            if len({e["date"] for e in events}) > 1:
                return "conflict", None
            if not events:
                return state, None
            chosen = next((e for e in events if e.get("bmo_amc")), events[0])
            if len({e["bmo_amc"] for e in events if e.get("bmo_amc")}) > 1:
                chosen = dict(chosen, bmo_amc=None)
            return "confirmed", chosen
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            html.etree.LxmlError,
        ) as error:
            print(cik, type(error).__name__)
            return "failed", None

    with ThreadPoolExecutor(max_workers=4) as pool:
        for cik, (state, event) in zip(groups, pool.map(inspect, groups)):
            for row in groups[cik]:
                if (ir or {}).get(row["ticker"], {}).get(
                    "status"
                ) == "identity_review" or row.get("tickerIdentityStatus") in (
                    "historical_alias",
                    "unconfirmed",
                ):
                    state_for_row = "identity_unconfirmed"
                elif event and event["date"] <= (row.get("latestPublishedDate") or ""):
                    state_for_row = "already_published"
                else:
                    state_for_row = state
                row.update(
                    releaseCheckedOn=day,
                    releaseCheck=state_for_row,
                    reportDate=None,
                    reportDateSource=None,
                    reportDateSourceUrl=None,
                    bmo_amc=None,
                )
                if state_for_row == "confirmed":
                    row.update(
                        reportDate=event["date"],
                        reportDateSource="official",
                        reportDateSourceUrl=event["sourceUrl"],
                        bmo_amc=event["bmo_amc"],
                    )
    return len(groups)


if __name__ == "__main__":
    root = Path(".")
    rows = json.loads(Path("data.json").read_text())
    mapping = json.loads(Path("sp500_mapping.json").read_text())
    today = datetime.now(ZoneInfo("America/New_York")).date()
    from ir_scan import daily_ir

    get = paced_sec(root)
    ir = daily_ir(rows, today)
    checked = refresh(rows, mapping, today, get, ir=ir)
    print(
        "Issuers checked:",
        checked,
        "Ticker outcomes:",
        Counter(r["releaseCheck"] for r in rows),
    )
    failures = sum(r["releaseCheck"] in ("failed", "missing_mapping") for r in rows)
    if checked and failures:
        print(f"::warning::{failures} tickers could not be verified. Dates withheld.")
    if checked:
        write_json_bundle({root / "data.json": rows})
