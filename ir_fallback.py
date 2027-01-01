"""Use independently reviewed company newsrooms when primary IR evidence is missing."""

from datetime import datetime
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from ir_discovery import STORY, allowed, stories, trusted
from ir_transport import pace

SOURCES = json.loads(Path(__file__).with_name("ir_fallbacks.json").read_text())


def approved(ticker, issuer):
    entry = SOURCES.get(ticker)
    if (
        not entry
        or issuer.get("identity") != "mapped"
        or entry["cik"] != issuer.get("cik")
        or entry["primary"] != issuer.get("ir")
    ):
        return []
    rooms = [
        u
        for u in entry["newsrooms"]
        if urlsplit(u).hostname
        and allowed(u, {urlsplit(u).hostname})
        and urlsplit(u).hostname not in trusted(issuer)
    ][:2]
    feed = entry.get("feed")
    if feed and allowed(feed, trusted(issuer)):
        rooms.append(feed)
    return rooms


def hosts_for(url):
    host = urlsplit(url).hostname
    # The corporate CSX news list links directly to its apex domain.
    return {"www.csx.com", "csx.com"} if host in ("www.csx.com", "csx.com") else {host}


def readable(page):
    return page["status"] == "200" and allowed(page["final"], hosts_for(page["url"]))


def index_key(url):
    parts = urlsplit(url)
    return parts.hostname, parts.path.rstrip("/")


def publisher_links(page, today):
    """Only dated releases on the issuer profile, never generic site navigation."""
    matches = []
    for label, url in page["links"]:
        if not re.fullmatch(
            r"https://www\.prnewswire\.com/news-releases/[\w%-]+\.html", url
        ):
            continue
        try:
            posted = datetime.strptime(label[:12], "%b %d, %Y").date()
        except ValueError:
            continue
        if not 0 <= (today - posted).days <= 120:
            continue
        headline = urlsplit(url).path.rsplit("/", 1)[-1].replace("-", " ")
        if STORY.search(headline) or STORY.search(label[:135]):
            matches.append((posted, url))
    # Preserve publisher order for same-day corrections.
    matches.sort(key=lambda item: item[0], reverse=True)
    return list(dict.fromkeys(url for _, url in matches))[:2]


def publisher_article(page, profile, expected_name=None):
    """Require an exact provider backlink and the matching PR Newswire byline."""
    if not readable(page) or page["final"] != page["url"]:
        return False
    return any(
        link == profile
        and name
        and (not expected_name or name == expected_name)
        and re.search(
            r"News provided by " + re.escape(name) + r" [A-Z][a-z]{2} \d{1,2}, \d{4},",
            page["text"],
        )
        for name, link in page["links"]
    )


def article_pages(ticker, origins, read, render):
    """Repeated static shells on JS news sites cannot serve as article evidence."""
    dynamic = SOURCES[ticker].get("dynamic")
    pages = {u: read(u) for u in origins}
    if not dynamic:
        return pages
    seen = set()
    stop = False
    for u, page in pages.items():
        if origins[u] != dynamic or not readable(page):
            continue
        if STORY.search(page["text"]) and page.get("title"):
            continue
        pages[u] = dict(page, status="unreadable")
        if stop or not render:
            continue
        pace(urlsplit(u).hostname, None)
        doc = render({ticker: (u, hosts_for(u))}).get(ticker)
        if not doc:
            continue
        if doc.get("limited") or doc["status"] in (
            "render_http_403",
            "render_http_429",
            "render_blocked",
        ):
            stop = True
        if not readable(doc):
            pages[u] = doc
        elif (
            not stop
            and doc["text"] != page["text"]
            and doc["text"] not in seen
            and STORY.search(doc["text"])
        ):
            pages[u] = doc
            seen.add(doc["text"])
    return pages


def recover(registry, base, extras, today, run, read, render=None):
    plans = {}
    for t, v in registry.items():
        urls = approved(t, v)
        if not urls:
            continue
        records = base[t] + extras.get(t, [])
        if any(
            p["status"] in ("429", "deferred_429", "render_http_429")
            or p.get("limited")
            for p in records
        ):
            continue
        plans[t] = urls
    return fetch_plans(registry, plans, base, extras, today, run, read, render)


def fetch_plans(registry, plans, base, extras, today, run, read, render=None):
    """Fetch already approved sources, sharing the daily request cache."""
    if not plans:
        return {}
    run(u for urls in plans.values() for u in urls)
    recovered = {}
    articles = {}
    jobs = {}
    for t, urls in plans.items():
        pages = []
        recovered[t] = pages
        for u in urls:
            p = dict(read(u), fallback="index")
            if u == SOURCES[t].get("feed") and p["status"] == "200":
                p["links"] = [
                    (l, v)
                    for l, v in p["links"]
                    if allowed(v, trusted(registry[t])) and v != u
                ]
                if p.get("kind") != "feed" or not p["links"]:
                    p["status"] = "feed_unreadable"
            if (
                urlsplit(u).hostname == "www.prnewswire.com"
                and p.get("final") != u
                and p["status"] == "200"
            ):
                p["status"] = "redirect"
            if (
                u == SOURCES[t].get("dynamic")
                and p["status"] in ("200", "unreadable")
                and p.get("final") == u
            ):
                jobs[t] = (u, hosts_for(u))
                # The static shell alone cannot establish a working index.
                p["status"] = "unreadable"
            name = SOURCES[t].get("publisherName")
            if name and urlsplit(u).hostname == "www.prnewswire.com" and readable(p):
                if (
                    p.get("title", "").strip()
                    != f"{name} News and Press Releases | PR Newswire"
                ):
                    p["status"] = "publisher_mismatch"
                else:
                    p["releaseLinks"] = publisher_links(p, today)
                    if not p["releaseLinks"]:
                        p["status"] = "no_recent_releases"
            pages.append(p)
    if jobs and render:
        for t, page in render(jobs).items():
            if page["status"] == "200" and not any(
                allowed(link, jobs[t][1])
                and link != page["url"]
                and (
                    STORY.search(label)
                    or re.search(
                        r"/(?:news(?:room)?|press-releases?|y?20\d\d)/[^/?]+",
                        urlsplit(link).path,
                        re.I,
                    )
                )
                for label, link in page["links"]
            ):
                page = dict(page, status="render_unreadable")
            recovered[t].append(dict(page, fallback="index"))

    for t, pages in recovered.items():
        matches = {}
        attempted = {r["url"] for r in base[t] + extras.get(t, [])}
        # Reserve article slots for issuer RSS before unrelated older stories.
        for p in sorted(pages, key=lambda page: page.get("kind") != "feed"):
            if not readable(p):
                continue
            v = dict(ir=p["url"], approvedHosts=list(hosts_for(p["url"])))
            if p.get("kind") == "feed":
                v["approvedHosts"] = list(trusted(registry[t]))
            links = p.get("releaseLinks") or stories(p, v, today)
            if p.get("kind") == "feed":
                links.extend(
                    url
                    for label, url in p["links"]
                    if re.search(r"conference call with analysts", label, re.I)
                )
            for link in links:
                if link not in plans[t] and link not in attempted:
                    matches.setdefault(link, p["url"])
        articles[t] = dict(list(matches.items())[:4])
    run(u for urls in articles.values() for u in urls)
    for t, urls in articles.items():
        titles = {p.get("title") for p in recovered[t] if readable(p)}
        indexes = {index_key(u) for u in plans[t]}
        indexes.update(index_key(p["final"]) for p in recovered[t] if readable(p))
        for u, p in article_pages(t, urls, read, render).items():
            origin = urls[u]
            if (
                urlsplit(origin).hostname == "www.prnewswire.com"
                and p["status"] == "200"
                and not publisher_article(p, origin, SOURCES[t].get("publisherName"))
            ):
                recovered[t].append(
                    dict(p, status="publisher_mismatch", fallback="article")
                )
                continue
            if readable(p) and index_key(p["final"]) in indexes:
                # Some newsrooms route genuine articles via query parameters.
                if p["final"] != u:
                    recovered[t].append(dict(p, status="redirect", fallback="article"))
                    continue
                if not p.get("title") or p["title"] in titles:
                    recovered[t].append(
                        dict(p, status="unreadable", fallback="article")
                    )
                    continue
            # Never attribute dates in a related-story carousel to the current article.
            text = re.split(
                r"\b(?:related (?:news|articles|press releases|stories)|more from the newsroom|also from this source|more releases from this source|share news release)\b",
                p.get("text", ""),
                maxsplit=1,
                flags=re.I,
            )[0]
            method = "newsroom"
            if origin == SOURCES[t].get("feed"):
                method = "rss"
            elif origin == SOURCES[t].get("dynamic"):
                method = "dynamic"
            elif urlsplit(origin).hostname == "www.prnewswire.com":
                method = "prnewswire"
            recovered[t].append(
                dict(
                    p,
                    text=text,
                    fallback="article",
                    discoveredVia=origin,
                    discoveryMethod=method,
                )
            )
    return recovered
