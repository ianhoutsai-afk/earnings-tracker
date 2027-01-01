"""Measure every registered RSS endpoint independently of primary IR availability."""

from collections import Counter
from ir_fallback import SOURCES, approved, fetch_plans, readable
from ir_discovery import trusted
from ir_media import feed_documents
from ir_scan import Q4_HOSTS, TODAY, read, run
from official_events import parse_expected_release
from phase4d import SOURCES as REGISTRY, pack, save


def audit(registry, today, fetch, lookup):
    plans = {}
    for t, entry in SOURCES.items():
        feed = entry.get("feed")
        if feed and t in registry and feed in approved(t, registry[t]):
            plans[t] = [feed]
    pages = fetch_plans(
        registry, plans, {t: [] for t in plans}, {}, today, fetch, lookup
    )
    rows = {}
    for t, (feed, *articles) in pages.items():
        events = []
        uncertain = False
        statuses = {}
        docs = []
        for doc in articles:
            if not readable(doc) or doc.get("kind") == "feed":
                statuses[doc["url"]] = (
                    doc["status"] if doc["status"] != "200" else "invalid_article"
                )
                continue
            statuses[doc["url"]] = "200"
            docs.append(doc)
        docs.extend(feed_documents(feed, registry[t]))
        for doc in docs:
            if doc.get("kind") == "rss_warning":
                uncertain = True
                continue
            try:
                event = parse_expected_release(
                    doc["text"], today, reject_conflicts=True, include_period=True
                )
            except ValueError:
                uncertain = True
                continue
            if event:
                events.append(
                    dict(
                        event,
                        sourceUrl=doc["url"],
                        method="rss_full" if "feedUrl" in doc else "article",
                    )
                )
        if len({e["date"] for e in events}) > 1:
            uncertain = True
        rows[t] = dict(
            feed=feed["url"],
            status=feed["status"],
            valid=readable(feed),
            denial=feed.get("denial"),
            entryTypes=dict(Counter(e["kind"] for e in feed.get("feedEntries", []))),
            entries=len(feed["links"]) if readable(feed) else 0,
            articles=statuses,
            candidates=events,
            uncertain=uncertain,
        )
    return rows


if __name__ == "__main__":
    Q4_HOSTS.update(
        h for v in REGISTRY.values() if v.get("layout") == "q4" for h in trusted(v)
    )
    results = audit(REGISTRY, TODAY, run, read)
    save("rss", pack(results))
    print("RSS", Counter(r["status"] for r in results.values()))
    print(
        "Valid unique feeds", len({r["feed"] for r in results.values() if r["valid"]})
    )
    assert len(results) == sum("feed" in entry for entry in SOURCES.values()) > 0
