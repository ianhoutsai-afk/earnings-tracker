"""Fetch public investor pages and dated announcements, retaining a local audit trail."""

import json, re, hashlib, gzip
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import time
from ir_transport import pace, retry_at, previous, validators

Q4_HOSTS = set()
from functools import lru_cache
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urldefrag
from datetime import datetime
from zoneinfo import ZoneInfo
from lxml import html
from ir_media import BLOCKED, enrich, feed_entries, feed_documents
from ir_pdf import extract_pdf_text, calendar_text
from ir_browser import render
from ir_fallback import recover, readable
from ir_diagnostics import explain
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import requests
from ir_discovery import allowed, entries, navigation, stories, trusted

TODAY = datetime.now(ZoneInfo("America/New_York")).date()
CACHE = Path(".sec_cache/ir") / TODAY.isoformat()


def path(url):
    return CACHE / (hashlib.sha256(url.encode()).hexdigest() + ".json.gz")


def read(url):
    return json.loads(gzip.decompress(path(url).read_bytes()))


@lru_cache(maxsize=None)
def host_lock(host):
    return Lock()


def limited(host):
    return CACHE.parent / (hashlib.sha256(host.encode()).hexdigest() + ".429")


def blocked_until(host):
    try:
        return float(limited(host).read_text())
    except (OSError, ValueError):
        return 0


def fetch(url):
    host = urlsplit(url).hostname
    with host_lock(host):
        old = read(url) if path(url).exists() else {}
        if (
            old.get("kind") == "feed"
            and old.get("status") == "200"
            and "feedEntries" not in old
        ):
            old = {}
        if old and (old["status"] not in ("429", "deferred_429") or old.get("retried")):
            return old
        until = blocked_until(host)
        if until > time.time():
            if old:
                return old
            row = dict(url=url, status="deferred_429", links=[], text="", retryAt=until)
        else:
            pace(host, "q4" if host in Q4_HOSTS else None)
            row = fetch_once(url)
            if old:
                row["retried"] = True
            if row["status"] == "429":
                limited(host).write_text(str(row.get("retryAt", retry_at(None))))
        path(url).write_bytes(gzip.compress(json.dumps(row).encode()))
        return row


def fetch_once(url):
    out = {
        "url": url,
        "at": datetime.now(ZoneInfo("UTC")).isoformat(),
        "status": "failed",
        "links": [],
        "text": "",
    }
    try:
        with requests.Session() as session:
            session.mount(
                "https://",
                HTTPAdapter(
                    max_retries=Retry(
                        total=2,
                        connect=1,
                        read=1,
                        backoff_factor=1,
                        status_forcelist=(502, 503, 504),
                        raise_on_status=False,
                        respect_retry_after_header=False,
                    )
                ),
            )
            return download(session, url, out)
    except Exception as exc:
        out["status"] = type(exc).__name__
    return out


def download(session, url, out):
    try:
        prior = previous(path(url))
        if prior.get("kind") == "feed" and "feedEntries" not in prior:
            prior = {}
        with session.get(
            url,
            headers={
                **validators(prior),
                "User-Agent": "EarningsTracker/1.0 (+https://ianhoutsai-afk.github.io/earnings-tracker/)",
            },
            timeout=(6, 12),
            stream=True,
        ) as r:
            out.update(status=str(r.status_code), final=r.url)
            if r.status_code == 403:
                # Collect only coarse signals, never denial bodies, cookies or identifiers.
                out["denial"] = {
                    "redirected": bool(r.history),
                    "crossHost": urlsplit(url).hostname != urlsplit(r.url).hostname,
                    "challenge": r.headers.get("cf-mitigated", "").lower()
                    == "challenge",
                    "retryAfterPresent": "Retry-After" in r.headers,
                }
            if r.status_code == 429:
                out["retryAt"] = retry_at(r.headers.get("Retry-After"))
            if r.status_code == 304 and prior and r.url == url and validators(prior):
                return dict(prior, at=out["at"], revalidated=True)
            if r.status_code == 200:
                out.update(
                    version=2,
                    etag=r.headers.get("ETag"),
                    modified=r.headers.get("Last-Modified"),
                )
                body = bytearray()
                for chunk in r.iter_content(65536):
                    body.extend(chunk)
                    if len(body) > 6 * 1024 * 1024:
                        break
                b = bytes(body)
                if len(b) > 6 * 1024 * 1024:
                    out["status"] = "truncated"
                elif b.startswith(b"%PDF") or "application/pdf" in r.headers.get(
                    "Content-Type", ""
                ):
                    text = extract_pdf_text(b)
                    out.update(
                        kind="pdf",
                        text=text,
                        status="200" if text else "pdf_unreadable",
                    )
                elif re.search(
                    rb"<(?:rss|feed|rdf:RDF)\b", b[:2048], re.I
                ) or re.search(
                    r"application/(rss|atom)\+xml", r.headers.get("Content-Type", "")
                ):
                    out.update(kind="feed", status="feed_unreadable")
                    items = feed_entries(b, r.url)
                    if items:
                        out.update(
                            status="200",
                            feedEntries=items,
                            links=[(e["label"], e["url"]) for e in items],
                        )
                else:
                    tree = html.fromstring(b)
                    scripts = len(tree.xpath("//script"))
                    for e in tree.xpath(
                        "//link[@href and (contains(@type,'rss') or contains(@type,'atom'))]"
                    ):
                        out["links"].append(
                            ["RSS " + e.get("title", ""), urljoin(r.url, e.get("href"))]
                        )
                    for e in tree.xpath("//style|//script|//noscript|//svg"):
                        e.drop_tree()
                    out["title"] = " ".join(tree.xpath("//title/text()"))[:180]
                    out["text"] = " ".join(" ".join(tree.itertext()).split())
                    for e in tree.xpath("//a[@href]"):
                        link = urldefrag(urljoin(r.url, e.get("href")))[0]
                        label = (
                            " ".join(e.text_content().split())
                            or e.get("aria-label")
                            or e.get("title")
                            or ""
                        )
                        if link.startswith("https://") and len(link) < 500 and label:
                            out["links"].append([label[:260], link])
                    blocked = BLOCKED.search(out["title"] + " " + out["text"][:180])
                    if blocked or re.search(
                        r"\boops[!,.:\s]+something went wrong\b",
                        out["text"][:180],
                        re.I,
                    ):
                        out.update(status="unreadable", text="", title="", links=[])
                        return out
                    if len(out["text"]) < 150:
                        out["status"] = "unreadable"
                    if (
                        scripts
                        and not blocked
                        and (
                            len(out["text"]) < 500
                            or re.search(
                                rb"module_(?:news|event)|q4\.(?:news|event)|data-reactroot|id=[\x22\x27](?:root|app|__next)[\x22\x27]|enable javascript|loading\.{3}",
                                b,
                                re.I,
                            )
                        )
                    ):
                        out["dynamic"] = True
    except Exception as exc:
        out["status"] = type(exc).__name__
    return out


def run(urls):
    CACHE.mkdir(exist_ok=True, parents=True)
    from collections import Counter

    from itertools import zip_longest

    groups = {}
    for u in sorted(set(urls)):
        groups.setdefault(urlsplit(u).hostname, []).append(u)
    ordered = (u for row in zip_longest(*groups.values()) for u in row if u)
    with ThreadPoolExecutor(max_workers=6) as pool:
        print(Counter(r["status"] for r in pool.map(fetch, ordered)), flush=True)


def targets(record, depth=1):
    """Compatibility helper for single-host callers."""
    v = {"ir": record["url"]}
    return (
        list(navigation(record, v).values())
        if depth == 1
        else stories(record, v, TODAY)
    )


def indexes(v):
    urls = entries(v)
    if path(v["ir"]).exists():
        urls.extend(navigation(read(v["ir"]), v).values())
    return list(dict.fromkeys(urls))


def urls_for(v, today):
    urls = indexes(v)
    for url in list(urls):
        if path(url).exists():
            urls.extend(stories(read(url), v, today))
    return list(dict.fromkeys(urls))


def crawl(s, today):
    Q4_HOSTS.update(
        h for v in s.values() if v.get("layout") == "q4" for h in trusted(v)
    )
    run(u for v in s.values() for u in entries(v))
    run(u for v in s.values() for u in indexes(v))
    run(u for v in s.values() for u in urls_for(v, today))


def pages(v, today=TODAY):
    return [read(u) for u in urls_for(v, today) if path(u).exists()]


def next_period(events):
    """Keep conflicts unless all distinct dates map to strictly increasing quarters."""
    periods = {}
    for item in events:
        periods.setdefault(item["date"], set()).add(item.get("period"))
    if len(periods) < 2 or any(len(p - {None}) != 1 for p in periods.values()):
        return events
    order = [next(iter(periods[d] - {None})) for d in sorted(periods)]
    if order != sorted(set(order)):
        return events
    return [e for e in events if e["date"] == min(periods)]


def scan_sources(
    registry, reviewed, today, *, extended=True, browser=False, metrics=None
):
    """Collect IR evidence separately from SEC checks. Skip stale ticker aliases."""
    from collections import Counter

    started = time.monotonic()
    crawl(registry, today)
    active = {
        t: r
        for t, r in reviewed.items()
        if t in registry
        and r["date"] >= today.isoformat()
        and r["cik"] == registry[t]["cik"]
    }
    run(r["sourceUrl"] for r in active.values())
    base = {t: pages(v, today) for t, v in registry.items()}

    def render_allowed(targets):
        rows = (
            render(
                {
                    t: (url, {h for h in hosts if blocked_until(h) <= time.time()})
                    for t, (url, hosts) in targets.items()
                    if blocked_until(urlsplit(url).hostname) <= time.time()
                },
                cache=CACHE / "browser",
            )
            if browser
            else {}
        )

        for r in rows.values():
            if r.get("limited"):
                limited(r["limited"]).write_text(str(retry_at(r.get("retryAfter"))))
        return rows

    extras = (
        enrich(registry, base, today, run, read, render_allowed) if extended else {}
    )
    results = evaluate(registry, base, extras, active, extended, today, {})
    primary_done = time.monotonic()
    if extended:
        # A readable IR landing page may have no announcement links at all.
        # Preserve explicit results, conflicts, withdrawals and rate limits.
        eligible = {
            t: registry[t]
            for t, row in results.items()
            if row["status"] == "no_match"
            or row["reason"] in ("access_denied", "redirect", "connection_failed")
        }

        def measure_batch(urls):
            batch = set(urls)
            metrics["batches"].append(
                {
                    "urls": len(batch),
                    "alreadyCached": sum(path(u).exists() for u in batch),
                }
            )
            run(batch)

        if metrics is not None:
            metrics["batches"] = []
        fallback = recover(
            eligible,
            base,
            extras,
            today,
            run if metrics is None else measure_batch,
            read,
            render_allowed,
        )
        fetched = time.monotonic()
        if fallback:
            results.update(
                evaluate(
                    {t: registry[t] for t in fallback},
                    base,
                    extras,
                    active,
                    extended,
                    today,
                    fallback,
                )
            )
        if metrics is not None:
            finished = time.monotonic()
            metrics.update(
                primarySeconds=round(primary_done - started, 3),
                fallbackSeconds=round(finished - primary_done, 3),
                fallbackFetchSeconds=round(fetched - primary_done, 3),
                fallbackTickers=len(fallback),
                fallbackAfterReadable=sum(
                    results[t]["rootStatus"] == "200" for t in fallback
                ),
            )
            print("IR timing", metrics, flush=True)
    print("IR outcomes:", Counter(r["status"] for r in results.values()))
    return results


def evaluate(registry, base, extras, active, extended, today, fallback):
    """Apply the same evidence and conflict rules before and after discovery."""
    from official_events import parse_expected_release
    from collections import Counter

    results = {}
    for t, v in registry.items():
        records = {r["url"]: r for r in base[t]}
        for r in extras.get(t, []):
            records[r["url"] + ("#render" if r.get("kind") == "dynamic" else "")] = r
        if not extended:
            records = {
                k: dict(r, status="unsupported") if r.get("kind") else r
                for k, r in records.items()
            }
        prior = active.get(t)
        if prior:
            records[prior["sourceUrl"]] = read(prior["sourceUrl"])
        for page in fallback.get(t, []):
            records.setdefault(
                page["url"]
                + (
                    "#render"
                    if page.get("kind") == "dynamic" and page["fallback"] == "index"
                    else ""
                ),
                page,
            )
        hosts = trusted(v)
        if prior:
            hosts.add(urlsplit(prior["sourceUrl"]).hostname)
        available = [
            r
            for r in records.values()
            if (
                readable(r)
                if r.get("fallback")
                else r["status"] == "200" and allowed(r["final"], hosts)
            )
        ]
        outcome = dict(
            status="no_match" if available else "unavailable",
            rootStatus=records[v["ir"]]["status"],
            fallbackPages={
                r["url"]: r["fallback"] for r in available if r.get("fallback")
            },
            fallbackOrigins={
                r["url"]: r["discoveredVia"]
                for r in available
                if r.get("discoveredVia")
            },
            readable=len(available),
            requested=len(records),
            layout=v.get("layout", "generic"),
            entrypoints=len(entries(v)),
            failures={
                u: r["status"] if r["status"] != "200" else "redirect"
                for u, r in records.items()
                if r not in available
            },
            media=[
                dict(
                    url=r["url"],
                    kind=r["kind"],
                    diagnostics={
                        k: r[k] for k in ("listReady", "blocked", "limited") if k in r
                    },
                    status=(
                        r["status"]
                        if (r.get("fallback") and readable(r))
                        or allowed(r.get("final", r["url"]), hosts)
                        else "redirect"
                    ),
                )
                for r in records.values()
                if "kind" in r
            ],
            feedCoverage={
                r["url"]: (
                    dict(Counter(item["kind"] for item in r["feedEntries"]))
                    if "feedEntries" in r
                    else {"legacy": len(r["links"])}
                )
                for r in available
                if r.get("kind") == "feed"
            },
            candidates=[],
        )
        results[t] = outcome
        if v["identity"] != "mapped":
            outcome["status"] = "identity_review"
            outcome["reason"] = "identity_review"
            continue
        documents = []
        for r in available:
            if r.get("kind") == "feed":
                documents.extend(feed_documents(r, v))
            elif r.get("fallback") != "index":
                documents.append(r)
        # Prefer the article URL when the source and inline copy both agree.
        documents.sort(key=lambda d: "feedUrl" in d)
        for r in documents:
            txt = calendar_text(r["text"]) if r.get("kind") == "pdf" else r["text"]
            if r.get("kind") == "rss_warning":
                outcome["status"] = "uncertain"
                continue
            headline = r.get("title", "")
            if re.search(
                r"(?i)(postpon|reschedul|cancel|delay).{0,60}(earnings|results)|(earnings|results).{0,60}(postpon|reschedul|cancel|delay)",
                headline,
            ):
                outcome["status"] = "uncertain"
                continue
            # Parse all readable content. Never require an earnings keyword in the page title.
            matched = (
                prior
                and "feedUrl" not in r
                and r["url"] == prior["sourceUrl"]
                and prior.get("excerptHash")
            )
            try:
                event = parse_expected_release(
                    txt, today, reject_conflicts=True, include_period=True
                )
            except ValueError as exc:
                outcome["status"] = (
                    "conflict" if "Conflicting" in str(exc) else "uncertain"
                )
                continue
            if matched:
                fragment = review_window(txt, prior["date"])
                unchanged = (
                    fragment
                    and hashlib.sha256(fragment.encode()).hexdigest()
                    == prior["excerptHash"]
                )
                if event and event["date"] != prior["date"]:
                    outcome["status"] = "conflict"
                    continue
                if unchanged:
                    outcome["candidates"].append(
                        dict(
                            date=prior["date"],
                            bmo_amc=prior["bmo_amc"],
                            period=(event or {}).get("period"),
                            sourceUrl=r["url"],
                            method="reviewed",
                        )
                    )
                    continue
                if not event:
                    outcome["status"] = "review_required"
                    continue
            if event:
                outcome["candidates"].append(
                    dict(
                        event,
                        sourceUrl=r["url"],
                        evidenceHash=hashlib.sha256(txt.encode()).hexdigest(),
                        method=(r.get("discoveryMethod", r.get("kind", "parsed"))),
                        **({"feedUrl": r["feedUrl"]} if "feedUrl" in r else {}),
                    )
                )
        if outcome["candidates"] and outcome["status"] == "no_match":
            outcome["candidates"] = next_period(outcome["candidates"])
            # Prefer a dated release over a homepage or rotating list.
            outcome["candidates"].sort(
                key=lambda e: (
                    e["sourceUrl"] in entries(v),
                    not e.get("bmo_amc"),
                    e["method"] != "reviewed",
                )
            )
            outcome["status"] = (
                "confirmed"
                if len({e["date"] for e in outcome["candidates"]}) == 1
                else "conflict"
            )
        planned = {
            u
            for page in records.values()
            for u in stories(page, v, today)
            if u in records
        }
        planned.update(u for u, r in records.items() if r.get("fallback") == "article")
        explain(outcome, records, documents, planned)
    return results


def review_window(text, day):
    dt = datetime.fromisoformat(day)
    pattern = (
        dt.strftime("%b")
        + r"\w*\.?\s+"
        + str(dt.day)
        + r"(?!\d)(?:st|th|rd|nd)?(?:,? "
        + str(dt.year)
        + ")?"
    )
    match = re.search(pattern, text, re.I)
    return text[max(0, match.start() - 130) : match.end() + 310] if match else None


def daily_ir(rows, today, *, automatic_only=False, browser=False):
    sources = json.loads(Path("ir_sources.json").read_text())
    pending = {
        r["ticker"] for r in rows if r.get("releaseCheckedOn") != today.isoformat()
    }
    if not pending:
        return {}
    results = scan_sources(
        {t: sources[t] for t in pending if t in sources},
        {} if automatic_only else json.loads(Path("ir_reviewed.json").read_text()),
        today,
        browser=browser,
    )
    audit = Path(".sec_cache/audit")
    audit.mkdir(parents=True, exist_ok=True)
    (audit / ("ir-automatic.json" if automatic_only else "ir.json")).write_text(
        json.dumps(results, indent=2)
    )
    return results


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--automatic-only",
        action="store_true",
        help="Do not seed discovery or dates with human reviews",
    )
    parser.add_argument("--browser", action="store_true")
    args = parser.parse_args()
    daily_ir(
        [{"ticker": t} for t in json.loads(Path("ir_sources.json").read_text())],
        TODAY,
        automatic_only=args.automatic_only,
        browser=args.browser,
    )
