"""Rank public navigation and announcements using URL patterns, never guessed dates."""

import re
from urllib.parse import urlsplit


# Layout signatures describe paths. A matching path does not prove vendor identity.
LAYOUTS = {
    "q4": (
        r"/default\.aspx|q4cdn\.com",
        r"/(?:news-details|press-release-details|news-release-details|event-details)/",
    ),
    "gcs": (
        r"gcs-web\.com|/news-releases/news-release-details/|/events/event-details/|/static-files/",
        r"/(?:news-releases/news-release-details|events/event-details|node)/",
    ),
    "investorroom": (
        r"investorroom\.com|/\d{4}-\d\d-\d\d-",
        r"/\d{4}-\d\d-\d\d-|[?&]item=",
    ),
    "detail": (r"/detail/\d+/", r"/detail/\d+/"),
    "wordpress": (r"/wp-content/|/wp-json/", r"/\d{4}/\d\d/"),
}
NAV = {
    "news": r"(?:financial (?:news|press releases|releases)|investor news|press releases?|news releases?|newsroom|pressroom|latest news|news(?: and events)?|events and news|announcements)",
    "events": r"(?:upcoming events|events(?: and presentations)?|investor events|financial schedules|financial calendar|earnings calendar|ir calendar|calendar|events and webcasts|webcasts and presentations)",
    "results": r"(?:quarterly (?:financial )?(?:earnings|results|reports)|earnings releases|financial results|earnings and reports)",
}
STORY = re.compile(
    r"earnings|financial.results|quarter.{0,50}(?:results|investor (?:conference )?call)|results.{0,32}quarter|[1-4]q\d\d.{0,25}call|(?:q[1-4]|fy).{0,12}results",
    re.I,
)
INTENT = re.compile(
    r"quarterly.{0,32}release dates|report.{0,55}quarter|webcast.{0,25}discuss|\bto (?:announce|release|report|host|hold|issue|webcast)|schedule|release date|announces? .{0,50}(?:call|date|timing)|updates? date|reminder|postpon|cancel|reschedul|conference call|earnings call|earnings date",
    re.I,
)


def layout(page):
    urls = " ".join([page.get("final", "")] + [u for _, u in page.get("links", [])])
    return next(
        (
            name
            for name, (pattern, _) in LAYOUTS.items()
            if re.search(pattern, urls, re.I)
        ),
        "generic",
    )


def trusted(v):
    return {urlsplit(v["ir"]).hostname, *v.get("approvedHosts", [])}


def allowed(url, hosts):
    try:
        p = urlsplit(url)
        return (
            p.scheme == "https"
            and p.hostname in hosts
            and p.port in (None, 443)
            and not p.username
            and not p.password
        )
    except ValueError:
        return False


def links(page, v):
    if page["status"] != "200" or not allowed(page["final"], trusted(v)):
        return
    for label, url in page["links"]:
        if not allowed(url, trusted(v)) or url.rstrip("/") == page["final"].rstrip("/"):
            continue
        if re.search(r"\.(?:pdf|zip|mp3|ics|xlsx|jpg|png)(?:$|[?#])", url, re.I):
            continue
        yield label, url


# Layout-specific navigation works even when a link is only labelled "View all".
INDEX_PATHS = {
    "q4": {
        "news": r"/(?:press-releases|news-releases|financial-releases|news)/default\.aspx",
        "events": r"/(?:events-and-presentations|events-presentations|events)/default\.aspx",
        "results": r"/(?:quarterly-results|quarterly-earnings)/default\.aspx",
    },
    "gcs": {
        "news": r"/(?:news-releases|press-releases|financial-news-releases|investor-news)",
        "events": r"/(?:events-and-presentations|events/upcoming-events|events)",
        "results": r"/(?:quarterly-results|quarterly-earnings)",
    },
    "investorroom": {
        "news": r"/(?:news-releases|news-room|press-releases|investor-news)",
        "events": r"/(?:events-and-presentations|events-presentations)",
    },
    "detail": {
        "news": r"/(?:news-events|news-and-events)/press-releases",
        "events": r"/(?:ir-calendar|events-presentations|events-and-presentations)",
    },
    "wordpress": {
        "news": r"/(?:category/)?(?:press-releases|investor-news|financial-news)",
        "events": r"/(?:investor-events|financial-calendar)",
    },
}


def index_type(url, provider):
    path = urlsplit(url).path.lower().rstrip("/")
    return next(
        (
            k
            for k, pattern in INDEX_PATHS.get(provider, {}).items()
            if re.search(pattern + "$", path)
        ),
        None,
    )


def navigation(page, v):
    choices = {}
    for label, url in links(page, v):
        key = re.sub(
            r"\s+",
            " ",
            label.lower()
            .replace("&", " and ")
            .replace("–", " ")
            .replace(" / ", " and "),
        ).strip()
        key = re.sub(r"^(?:view|see) all ", "", key)
        inferred = index_type(url, v.get("layout", "generic"))
        for kind, pattern in NAV.items():
            if inferred != kind and not re.fullmatch(pattern, key):
                continue
            if re.search(r"/\d{4}(?:\.aspx)?/?$", url):
                continue
            score = (
                (
                    5
                    if key
                    in (
                        "financial releases",
                        "financial news",
                        "press releases",
                        "upcoming events",
                        "financial calendar",
                        "earnings calendar",
                    )
                    else 0
                )
                + int("investor" in url)
                + 2 * int(inferred == kind)
            )
            if kind not in choices or score > choices[kind][0]:
                choices[kind] = (score, url)
    return {k: u for k, (_, u) in choices.items()}


def entries(v):
    return list(
        dict.fromkeys(
            [v["ir"]]
            + [u for u in v.get("entrypoints", {}).values() if allowed(u, trusted(v))]
        )
    )


def stories(page, v, today):
    pattern = LAYOUTS.get(v.get("layout"), ("", None))[1]
    ranked = {}
    for label, url in links(page, v):
        slug = urlsplit(url).path
        key = (
            (label + " " + slug.removesuffix("/default.aspx").split("/")[-1])
            .lower()
            .replace("-", " ")
            .replace("_", " ")
        )
        # Some issuer newsrooms label every article 'Read more' and use numeric IDs.
        article = re.search(
            r"(?i)/press-releases/\d{4}/pressrelease_\d+|/news-releases/news-release-details/|/press-release-details/|/news-details/",
            slug,
        )
        if not (STORY.search(key) and INTENT.search(key)) and not (
            (article or (pattern and re.search(pattern, slug, re.I)))
            and label.lower() in ("read more", "learn more", "view release")
        ):
            continue
        years = [int(x) for x in re.findall(r"\b20[0-9]{2}\b", key)]
        if years and max(years) < today.year - 1:
            continue
        score = 3 if pattern and re.search(pattern, slug, re.I) else 0
        if re.search(r"cancel|postpon|reschedul|updates? date", key):
            score += 8
        if years:
            score += min(4, max(years) - today.year + 2)
        if re.search(r"to (?:release|announce|report|host)|release date|earnings call", key):
            score += 3
        ranked[url] = max(score, ranked.get(url, 0))
    return sorted(ranked, key=ranked.get, reverse=True)[:4]
