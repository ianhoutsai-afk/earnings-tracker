from datetime import date
from unittest import TestCase
from unittest.mock import patch
import ir_scan
from ir_fallback import approved, SOURCES
from ir_discovery import trusted
import json
from pathlib import Path
from urllib.parse import urlsplit

DAY = date(2026, 12, 30)
HOME = "https://ir.example.org"
NEWS = "https://news.example.org/"
ARTICLE = NEWS + "to-report-earnings"
NOTICE = "Example will report quarterly earnings on February 2, 2027."
V = dict(ir=HOME, cik="1", identity="mapped")
DENIED = dict(url=HOME, status="403", links=[], text="")
ENTRY = dict(
    url=NEWS,
    final=NEWS,
    status="200",
    links=[("To report earnings", ARTICLE)],
    text=NOTICE,
)
STORY = dict(ENTRY, title="Quarterly earnings", url=ARTICLE, final=ARTICLE, links=[])


class Fallback(TestCase):
    def test_registry_scope(self):
        registry = json.loads(Path("ir_sources.json").read_text())
        for t, entry in SOURCES.items():
            v = registry[t]
            expected = list(entry["newsrooms"])
            if "feed" in entry:
                expected.append(entry["feed"])
            if "dynamic" in entry:
                self.assertIn(entry["dynamic"], entry["newsrooms"])
            self.assertTrue(expected)
            self.assertEqual(approved(t, v), expected)
            for u in entry["newsrooms"]:
                self.assertNotIn(urlsplit(u).hostname, trusted(v))
            self.assertEqual(approved(t, dict(v, cik="0")), [])
            self.assertEqual(approved(t, dict(v, identity="unconfirmed")), [])

    def scan(self, root=DENIED, news=ENTRY, article=STORY):
        calls = []
        with patch.dict(
            SOURCES, {"X": dict(cik="1", primary=HOME, newsrooms={NEWS: HOME})}
        ), patch("ir_scan.crawl"), patch("ir_scan.pages", return_value=[root]), patch(
            "ir_scan.run", side_effect=calls.extend
        ), patch(
            "ir_scan.read", side_effect={NEWS: news, ARTICLE: article}.__getitem__
        ):
            result = ir_scan.scan_sources({"X": V}, {}, DAY)["X"]
        return result, calls

    def test_403_recovers_article_only(self):
        row, calls = self.scan()
        self.assertEqual(calls, [NEWS, ARTICLE])
        self.assertEqual(row["rootStatus"], "403")
        self.assertEqual(row["candidates"][0]["sourceUrl"], ARTICLE)
        self.assertEqual(row["candidates"][0]["method"], "newsroom")

    def test_no_request_for_success_or_rate_limit(self):
        for root in [
            dict(DENIED, status="429"),
            dict(DENIED, status="200", final=HOME, text=NOTICE),
            dict(
                DENIED, status="200", final=HOME, text="Earnings release was postponed."
            ),
        ]:
            self.assertEqual(self.scan(root=root)[1], [])

    def test_reject_untrusted_links_and_redirects(self):
        bad = "https://elsewhere.invalid/to-report-earnings"
        row, calls = self.scan(news=dict(ENTRY, links=[("To report earnings", bad)]))
        self.assertEqual(calls, [NEWS])
        self.assertEqual(row["reason"], "announcement_not_found")
        self.assertFalse(self.scan(article=dict(STORY, final=bad))[0]["candidates"])
        self.assertEqual(self.scan(news=dict(ENTRY, final=bad))[1], [NEWS])

    def test_related_and_call_not_release(self):
        for text in [
            "Old article. Related news " + NOTICE,
            "We will host an earnings call on February 2, 2027.",
            "Tentative earnings release February 2, 2027",
        ]:
            self.assertFalse(self.scan(article=dict(STORY, text=text))[0]["candidates"])

    def test_article_redirect_to_index_is_not_evidence(self):
        for dest in (NEWS, NEWS + "?from=old"):
            row, _ = self.scan(article=dict(STORY, final=dest))
            self.assertFalse(row["candidates"])
            self.assertEqual(row["failures"][ARTICLE], "redirect")
            self.assertEqual(row["reason"], "announcement_unreadable")

    def test_error_template_is_not_a_readable_newsroom(self):
        from unittest.mock import MagicMock

        session = MagicMock()
        response = session.get.return_value.__enter__.return_value
        response.status_code = 200
        response.url = NEWS
        response.headers = {}
        response.iter_content.return_value = [
            b"<html>Contact Us Branch &amp; ATM Locator Oops, Something went wrong."
            b"<a href='/to-report-earnings'>To report earnings</a>"
            + b"x" * 200
            + b"</html>"
        ]
        with patch("ir_scan.previous", return_value={}):
            page = ir_scan.download(session, NEWS, dict(ENTRY))
        self.assertEqual(page["status"], "unreadable")
        self.assertEqual(page["text"], "")
        self.assertEqual(page["links"], [])
        self.assertEqual(self.scan(news=page)[1], [NEWS])

    def test_query_article_requires_distinct_title(self):
        url = NEWS + "?cn=to-report-earnings"
        index = dict(ENTRY, title="Newsroom", links=[("To report earnings", url)])
        with patch(__name__ + ".ARTICLE", url):
            article = dict(STORY, title="Newsroom", final=url, url=url)
            row, _ = self.scan(news=index, article=article)
            self.assertFalse(row["candidates"])
            self.assertEqual(row["failures"][url], "unreadable")
            row, _ = self.scan(
                news=index, article=dict(article, title="To report earnings")
            )
            self.assertEqual(row["candidates"][0]["sourceUrl"], url)

    def test_feed_is_discovery_only(self):
        from ir_fallback import recover

        feed = HOME + "/rss"
        article = HOME + "/to-report-earnings"
        p = dict(
            ENTRY,
            url=feed,
            final=feed,
            kind="feed",
            links=[(NOTICE, ARTICLE), ("To report earnings", article)],
        )
        entry = dict(cik="1", primary=HOME, newsrooms={}, feed=feed)
        pages = {feed: p, article: dict(STORY, url=article, final=article)}
        with patch.dict(SOURCES, {"X": entry}):

            def scan():
                return recover(
                    {"X": V}, {"X": [DENIED]}, {}, DAY, list, pages.__getitem__
                )["X"]

            index, story = scan()
            self.assertEqual(index["links"], [("To report earnings", article)])
            self.assertEqual(story["discoveredVia"], feed)
            p.pop("kind")
            self.assertEqual(scan()[0]["status"], "feed_unreadable")
            entry["feed"] = NEWS
            self.assertEqual(approved("X", V), [])

    def test_publisher_identity(self):
        from ir_fallback import publisher_article

        profile = "https://www.prnewswire.com/news/example/"
        u = "https://www.prnewswire.com/news-releases/example.html"
        p = dict(
            STORY,
            url=u,
            final=u,
            links=[("Example", profile)],
            text="News provided by Example Dec 18, 2026, 08:00 ET " + NOTICE,
        )
        self.assertTrue(publisher_article(p, profile))
        self.assertFalse(publisher_article(p, profile + "other/"))
        self.assertFalse(
            publisher_article(
                dict(p, text=p["text"].replace("Example", "Other")), profile
            )
        )

    def test_dynamic_shell_and_denial(self):
        from ir_fallback import recover
        from unittest.mock import Mock

        entry = dict(cik="1", primary=HOME, newsrooms={NEWS: HOME}, dynamic=NEWS)
        pages = {NEWS: dict(ENTRY, links=[]), ARTICLE: STORY}
        render = Mock(return_value={"X": dict(ENTRY, kind="dynamic")})
        with patch.dict(SOURCES, {"X": entry}):

            def scan():
                return recover(
                    {"X": V}, {"X": [DENIED]}, {}, DAY, list, pages.__getitem__, render
                )["X"]

            shell, index, article = scan()
            self.assertEqual(shell["status"], "unreadable")
            self.assertEqual(article["url"], ARTICLE)
            render.return_value = {
                "X": dict(ENTRY, kind="dynamic", links=[("About", NEWS + "about")])
            }
            self.assertEqual(scan()[1]["status"], "render_unreadable")
            render.reset_mock()
            pages[NEWS]["status"] = "403"
            self.assertEqual(len(scan()), 1)
            render.assert_not_called()

    def test_report_must_explicitly_share_call_date(self):
        from official_events import parse_expected_release

        text = (
            "Conference call with investment analysts at 10:00 a.m. EST on Tuesday, February 2, 2027. "
            "The purpose of the call is to provide an update on Example's results, as reflected in "
            "the company’s Fourth Quarter and Full Year 2026 Performance Report, to be issued that morning."
        )
        event = parse_expected_release(text, DAY)
        self.assertEqual(event["date"], "2027-02-02")
        self.assertIsNone(event["bmo_amc"])
        for other in (
            "to be discussed that morning",
            "expected to be issued that morning",
            "to be issued the following morning",
        ):
            self.assertIsNone(
                parse_expected_release(
                    text.replace("to be issued that morning", other), DAY
                )
            )

    def test_dynamic_article_requires_body_and_stops_on_denial(self):
        from ir_fallback import article_pages
        from unittest.mock import Mock

        other = ARTICLE + "-2"
        origins = {ARTICLE: NEWS, other: NEWS}

        def shell(u):
            return dict(STORY, url=u, final=u, text="News navigation", title="")

        with patch.dict(SOURCES, {"X": {"dynamic": NEWS}}), patch("ir_fallback.pace"):
            render = Mock(return_value={"X": dict(STORY, status="render_http_403")})
            pages = article_pages("X", origins, shell, render)
            self.assertEqual(pages[ARTICLE]["status"], "render_http_403")
            self.assertEqual(pages[other]["status"], "unreadable")
            render.assert_called_once()
            pages = article_pages(
                "X", {ARTICLE: NEWS}, shell, lambda jobs: {"X": STORY}
            )
            self.assertEqual(pages[ARTICLE]["text"], NOTICE)

    def test_readable_landing_without_date_uses_fallback(self):
        row, calls = self.scan(root=dict(DENIED, status="200", final=HOME))
        self.assertEqual(calls, [NEWS, ARTICLE])
        self.assertEqual(row["rootStatus"], "200")
        self.assertEqual(row["status"], "confirmed")

    def test_rss_after_readable_primary_and_no_duplicate_requests(self):
        feed = HOME + "/rss"
        story = HOME + "/to-report-earnings"
        entry = dict(cik="1", primary=HOME, newsrooms={}, feed=feed)
        root = dict(DENIED, status="200", final=HOME, text="Investor overview")
        pages = {
            feed: dict(
                ENTRY,
                kind="feed",
                url=feed,
                final=feed,
                links=[("To report earnings", story)],
            ),
            story: dict(STORY, url=story, final=story),
        }
        calls = []
        with patch.dict(SOURCES, {"X": entry}), patch("ir_scan.crawl"), patch(
            "ir_scan.pages", return_value=[root]
        ), patch("ir_scan.run", side_effect=calls.extend), patch(
            "ir_scan.read", side_effect=pages.__getitem__
        ):
            result = ir_scan.scan_sources({"X": V}, {}, DAY)["X"]
        self.assertEqual(calls, [feed, story])
        self.assertEqual(result["candidates"][0]["method"], "rss")
        self.assertEqual(result["fallbackOrigins"], {story: feed})

    def test_no_extra_traffic_during_partial_rate_limit(self):
        from ir_fallback import recover

        root = dict(DENIED, status="200", final=HOME)
        blocked = dict(DENIED, url=HOME + "/events", status="429")
        entry = dict(cik="1", primary=HOME, newsrooms={NEWS: HOME})
        with patch.dict(SOURCES, {"X": entry}):
            result = recover(
                {"X": V}, {"X": [root]}, {"X": [blocked]}, DAY, self.fail, self.fail
            )
        self.assertEqual(result, {})

    def test_rss_audit_distinguishes_readable_feed_and_denied_article(self):
        from ir_rss_audit import audit

        feed = HOME + "/rss"
        article = HOME + "/to-report-earnings"
        entry = dict(cik="1", primary=HOME, newsrooms={}, feed=feed)
        pages = {
            feed: dict(
                ENTRY,
                kind="feed",
                url=feed,
                final=feed,
                links=[(NOTICE, article), ("To report earnings", article)],
            ),
            article: dict(DENIED, url=article),
        }
        with patch.dict(SOURCES, {"X": entry}, clear=True):
            row = audit({"X": V}, DAY, list, pages.__getitem__)["X"]
        self.assertTrue(row["valid"])
        self.assertEqual(row["articles"], {article: "403"})
        self.assertFalse(row["candidates"])

    def test_rss_audit_excludes_redirect_and_wrong_issuer(self):
        from ir_rss_audit import audit

        feed = HOME + "/rss"
        entry = dict(cik="1", primary=HOME, newsrooms={}, feed=feed)
        pages = {
            feed: dict(
                ENTRY,
                kind="feed",
                url=feed,
                final=NEWS,
                links=[("To report earnings", HOME + "/article")],
            )
        }
        with patch.dict(SOURCES, {"X": entry, "Y": entry}, clear=True):
            rows = audit({"X": V, "Y": dict(V, cik="2")}, DAY, list, pages.__getitem__)
        self.assertEqual(set(rows), {"X"})
        self.assertFalse(rows["X"]["valid"])
        self.assertFalse(rows["X"]["articles"])


class PublisherRecovery(TestCase):
    profile = "https://www.prnewswire.com/news/example/"
    article = "https://www.prnewswire.com/news-releases/quarterly-earnings-1.html"

    def scan(
        self,
        *,
        title="Example",
        byline="Example",
        release=NOTICE,
        root=DENIED,
        posted="Dec 18, 2026",
    ):
        index = dict(
            ENTRY,
            url=self.profile,
            final=self.profile,
            title=title + " News and Press Releases | PR Newswire",
            links=[(posted + ", 10:00 ET Earnings", self.article)],
        )
        story = dict(
            STORY,
            url=self.article,
            final=self.article,
            links=[(byline, self.profile)],
            text=f"News provided by {byline} Dec 18, 2026, 10:00 ET {release}",
        )
        entry = dict(
            cik="1",
            primary=HOME,
            newsrooms={self.profile: self.article},
            publisherName="Example",
        )
        docs = {self.profile: index, self.article: story}
        with patch.dict(SOURCES, {"X": entry}), patch("ir_scan.crawl"), patch(
            "ir_scan.pages", return_value=[root]
        ), patch("ir_scan.run"), patch("ir_scan.read", side_effect=docs.__getitem__):
            return ir_scan.scan_sources({"X": V}, {}, DAY)["X"]

    def test_release_and_later_call(self):
        release = (
            "We will discuss financial results on January 20, 2027. "
            "We will issue fourth-quarter financial results and forward outlook "
            "after the market closes on Tuesday, January 19, 2027."
        )
        for root in (
            DENIED,
            dict(DENIED, status="ConnectionError"),
            dict(DENIED, status="200", final="https://elsewhere.invalid/"),
        ):
            row = self.scan(root=root, release=release)
            self.assertEqual(row["status"], "confirmed")
            (event,) = row["candidates"]
            self.assertEqual(
                (event["date"], event["bmo_amc"], event["method"]),
                ("2027-01-19", "AMC", "prnewswire"),
            )

    def test_reject_wrong_profile_or_author_and_related_stories(self):
        for opts in (
            dict(title="Other"),
            dict(byline="Other"),
            dict(release="Other. More Releases From This Source " + NOTICE),
            dict(release="Other. Also from this source " + NOTICE),
        ):
            self.assertFalse(self.scan(**opts)["candidates"])
        for posted in ("May 01, 2026", "Jan 01, 2027", "undated"):
            self.assertEqual(self.scan(posted=posted)["status"], "unavailable")

    def test_publisher_link_limits(self):
        from ir_fallback import publisher_links

        urls = [self.article.replace("-1.", f"-{n}.") for n in (1, 2, 3)]
        page = dict(
            links=[(f"Dec {n:02}, 2026, Earnings", u) for n, u in enumerate(urls, 1)]
            + [
                ("Dec 29, 2026, Earnings", ARTICLE),
                ("Dec 29, 2026, Earnings", self.profile),
                ("Dec 03, 2026, Earnings", urls[2]),
            ]
        )
        self.assertEqual(publisher_links(page, DAY), [urls[2], urls[1]])
