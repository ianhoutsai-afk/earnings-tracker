"""Additional issuer sources. Keep individual feed entries and pages separate."""

import re
from urllib.parse import urljoin, urlsplit, urldefrag
from lxml import etree, html
from ir_discovery import allowed, trusted, stories, STORY, INTENT

FEED = re.compile(r"\b(?:rss|atom)\b|\.rss(?:$|\?)", re.I)
PDF = re.compile(r"(?:\.pdf|/pdf)(?:$|[?#])", re.I)
BLOCKED = re.compile(
    r"just a moment|access denied|captcha|request rejected|attention required|page not found|verify you are human|checking your browser",
    re.I,
)


def feed_items(body, url):
    root = etree.fromstring(
        body, etree.XMLParser(resolve_entities=False, no_network=True)
    )
    if root.getroottree().docinfo.doctype or etree.QName(root).localname not in (
        "rss",
        "feed",
        "RDF",
    ):
        return []
    items = []
    for entry in root.xpath("//*[local-name()='item' or local-name()='entry']")[:40]:
        parts = []
        link = ""
        for child in entry:
            if not isinstance(child.tag, str):
                continue
            name = etree.QName(child).localname
            raw = " ".join(child.itertext()).strip()
            if name == "link" and child.get("rel", "alternate") == "alternate":
                link = child.get("href") or raw
            if (
                name in ("title", "description", "summary", "content", "encoded")
                and raw
            ):
                fragment = html.fragment_fromstring(raw, create_parent=True)
                for el in fragment.xpath("//script|//style"):
                    el.drop_tree()
                parts.append(" ".join(" ".join(fragment.itertext()).split()))
        if parts:
            items.append((". ".join(parts), urldefrag(urljoin(url, link))[0]))
    return items


def extra_links(page, v, today):
    feeds, pdfs = {}, {}
    if page["status"] != "200" or not allowed(page["final"], trusted(v)):
        return [], []
    for label, url in page["links"]:
        if not allowed(url, trusted(v)):
            continue
        key = re.sub(r"[-_+]", " ", label + " " + urlsplit(url).path.split("/")[-1])
        if PDF.search(url):
            if re.search("transcript|presentation|supplement|slides", key, re.I):
                continue
            if (STORY.search(key) and INTENT.search(key)) or re.search(
                r"(?:financial|earnings|investor) calendar|financial reporting schedule|upcoming earnings releases|quarterly earnings announcement",
                key,
                re.I,
            ):
                years = re.findall(r"\b20\d\d\b", key)
                if not years or int(max(years)) >= today.year - 1:
                    pdfs[url] = max(years, default="")
        elif FEED.search(label + " " + url) and not re.search(
            r"sec filings|stock quote", label, re.I
        ):
            feeds[url] = bool(re.search(r"press|news|release", label + url, re.I))
    return (
        sorted(feeds, key=feeds.get, reverse=True)[:2],
        sorted(pdfs, key=pdfs.get, reverse=True)[:2],
    )


def render_targets(records, v):
    def priority(r):
        url = r.get("url", "")
        for index, name in enumerate(("news", "events", "calendar", "results")):
            if v.get("entrypoints", {}).get(name) == url:
                return index
        return 4

    for r in sorted(records, key=priority):
        if (
            r.get("dynamic")
            and r["status"] in ("200", "unreadable")
            and allowed(r["final"], trusted(v))
        ):
            yield r["final"]


def enrich(registry, base, today, run, read, render):
    """Bound extra requests per issuer. Only follow links on approved pages."""
    plans = {}
    for t, v in registry.items():
        if v["identity"] != "mapped":
            continue
        feeds = dict.fromkeys(u for u in v.get("feeds", []) if allowed(u, trusted(v)))
        pdfs = dict.fromkeys(
            u for u in v.get("pdfCalendars", []) if allowed(u, trusted(v))
        )
        for page in base[t]:
            f, p = extra_links(page, v, today)
            feeds.update(dict.fromkeys(f))
            pdfs.update(dict.fromkeys(p))
        plans[t] = list(feeds)[:3] + list(pdfs)[:3]
    run(url for urls in plans.values() for url in urls)
    extras = {t: [] for t in registry}
    queue = {}
    from official_events import parse_expected_release

    for t in plans:
        v = registry[t]
        if any(
            r["status"] == "200"
            and allowed(r["final"], trusted(v))
            and parse_expected_release(r["text"], today)
            for r in base[t]
        ):
            continue
        queue[t] = list(dict.fromkeys(render_targets(base[t], v)))[:3]
    for _ in range(3):
        jobs = {}
        members = {}
        owners = {}
        for t, urls in queue.items():
            if not urls:
                continue
            url = urls.pop(0)
            hosts = trusted(registry[t])
            key = (registry[t].get("cik", t), url, tuple(sorted(hosts)))
            leader = members.setdefault(key, t)
            jobs[leader] = (url, hosts)
            owners[t] = leader
        if not jobs:
            break
        rendered = render(jobs)
        for t, leader in owners.items():
            if leader not in rendered:
                continue
            page = rendered[leader]
            extras[t].append(page)
            if (
                page.get("limited")
                or page["status"]
                in ("render_http_403", "render_http_429", "render_blocked")
                or (page["status"] == "200" and page.get("listReady", True))
            ):
                queue[t] = []
    follow = {}
    for t, urls in plans.items():
        v = registry[t]
        links = []
        for url in urls:
            page = read(url)
            extras[t].append(page)
            if (
                page.get("kind") == "feed"
                and page["status"] == "200"
                and allowed(page["final"], trusted(v))
            ):
                links.extend(stories(page, v, today))
        for page in extras[t]:
            if page.get("kind") == "dynamic":
                links.extend(stories(page, v, today))
                feeds, pdfs = extra_links(page, v, today)
                links.extend(feeds + pdfs)
        seen = {r["url"] for r in base[t] + extras[t]}
        follow[t] = [u for u in dict.fromkeys(links) if u not in seen][:6]
    run(u for urls in follow.values() for u in urls)
    for t, urls in follow.items():
        extras[t].extend(read(u) for u in urls)
    return extras
