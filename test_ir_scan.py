import json
from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from ir_scan import scan_sources, targets
from release_dates import refresh

DAY = date(2026, 12, 19)
URL = "https://ir.example.org"
RELEASE = dict(
    url=URL,
    final=URL,
    status="200",
    title="Quarterly earnings",
    links=[],
    text="The company will release quarterly financial results on January 26, 2027.",
)


class InvestorRelations(TestCase):
    def test_registry_and_evidence_match_issuers(self):
        sources = json.loads(Path("ir_sources.json").read_text())
        mapping = json.loads(Path("sp500_mapping.json").read_text())
        rows = json.loads(Path("data.json").read_text())
        self.assertEqual(set(sources), {row["ticker"] for row in rows})
        for ticker, source in sources.items():
            self.assertEqual(int(source["cik"]), int(mapping[ticker]["cik"]))
            self.assertTrue(source["ir"].startswith("https://"))
        for ticker, entry in json.loads(Path("ir_reviewed.json").read_text()).items():
            self.assertEqual(entry["cik"], sources[ticker]["cik"])
            self.assertEqual(sources[ticker]["identity"], "mapped")
            self.assertTrue(entry["sourceUrl"].startswith("https://"))
            self.assertGreaterEqual(
                date.fromisoformat(entry["date"]),
                date.fromisoformat(entry["reviewedOn"]),
            )

    def test_crawl_scope(self):
        page = dict(
            RELEASE,
            links=[
                ("Events", URL + "/events"),
                ("News", "https://elsewhere.example/news"),
            ],
        )
        self.assertEqual(targets(page), [URL + "/events"])

    @patch("ir_scan.run")
    @patch("ir_scan.crawl")
    def test_call_and_unavailable_pages_never_supply_dates(self, crawl, run):
        s = {"ABC": dict(identity="mapped", ir=URL, cik="1")}
        for txt, status, expected in [
            (RELEASE["text"], "200", "confirmed"),
            ("We will host our earnings call on January 26, 2027.", "200", "no_match"),
            ("", "403", "unavailable"),
        ]:
            with patch(
                "ir_scan.pages", return_value=[dict(RELEASE, text=txt, status=status)]
            ):
                self.assertEqual(scan_sources(s, {}, DAY)["ABC"]["status"], expected)

    def test_sec_ir_conflict_withheld(self):
        ir = {
            "ABC": dict(
                status="confirmed",
                candidates=[dict(date="2027-01-26", sourceUrl=URL, bmo_amc=None)],
            )
        }
        for state, expected in [
            (("not_found", None), "2027-01-26"),
            (
                (
                    "confirmed",
                    dict(
                        date="2027-01-27", sourceUrl="https://www.sec.gov", bmo_amc=None
                    ),
                ),
                None,
            ),
        ]:
            rows = [dict(ticker="ABC")]
            with patch("release_dates.resolve", return_value=state):
                refresh(rows, {"ABC": dict(cik="1")}, DAY, None, ir=ir)
            self.assertEqual(rows[0]["reportDate"], expected)

    def test_platform_indexes_and_announcements(self):
        from ir_discovery import navigation, stories

        for layout, path, story in [
            (
                "q4",
                "/news/default.aspx",
                "/news-details/2029/example-to-report-q1-earnings/default.aspx",
            ),
            (
                "gcs",
                "/news-releases",
                "/news-releases/news-release-details/group-to-announce-earnings",
            ),
            ("investorroom", "/news-room", "/2029-01-02-example-to-report-earnings"),
            ("wordpress", "/category/investor-news/", "/2029/01/to-announce-results"),
            (
                "detail",
                "/news-events/press-releases",
                "/news-events/press-releases/detail/144/announcement",
            ),
        ]:
            v = dict(ir=URL, layout=layout)
            root = dict(RELEASE, links=[("View all", URL + path)])
            self.assertEqual(navigation(root, v), dict(news=URL + path))
            page = dict(
                RELEASE,
                links=[("Example schedules quarterly earnings call", URL + story)],
            )
            self.assertEqual(stories(page, v, date(2029, 1, 1)), [URL + story])

    def test_cross_host_requires_approved_company_host(self):
        from ir_discovery import stories

        v = dict(ir=URL)
        link = "https://news.example.org/q2-earnings-reminder"
        page = dict(RELEASE, links=[("Learn more", link)])
        self.assertEqual(stories(page, v, DAY), [])
        v["approvedHosts"] = ["news.example.org"]
        self.assertEqual(stories(page, v, DAY), [link])

    def test_distinct_periods_and_same_quarter_conflicts(self):
        from ir_scan import next_period

        a = dict(date="2027-01-19", period="2026Q4")
        b = dict(date="2027-04-12", period="2027Q1")
        self.assertEqual(next_period([b, a]), [a])
        for alternative in [dict(b, period="2026Q4"), dict(b, period=None)]:
            self.assertEqual(len(next_period([a, alternative])), 2)

    @patch("ir_scan.run")
    @patch("ir_scan.crawl")
    def test_homepage_can_fail_without_losing_an_announcement(self, crawl, run):
        root = dict(RELEASE, status="403", text="")
        page = dict(RELEASE, url=URL + "/news", title="Company update")
        with patch("ir_scan.pages", return_value=[root, page]):
            result = scan_sources({"ABC": dict(ir=URL, identity="mapped")}, {}, DAY)
        self.assertEqual(result["ABC"]["status"], "confirmed")
        self.assertEqual(result["ABC"]["candidates"][0]["sourceUrl"], URL + "/news")

    @patch("ir_scan.run")
    @patch("ir_scan.crawl")
    def test_review_keeps_explicit_quarter_in_newer_schedule(self, crawl, run):
        import hashlib
        from ir_scan import review_window

        first = dict(
            RELEASE,
            text="Fourth Quarter 2026 Results: To be announced pre-market open on January 18, 2027.",
        )
        later = dict(
            RELEASE,
            url=URL + "/news",
            text="First Quarter 2027 Results: To be announced pre-market open on April 19, 2027.",
        )
        evidence = dict(date="2027-01-18", sourceUrl=URL, cik="1", bmo_amc="BMO")
        evidence["excerptHash"] = hashlib.sha256(
            review_window(first["text"], evidence["date"]).encode()
        ).hexdigest()
        with (
            patch("ir_scan.pages", return_value=[first, later]),
            patch("ir_scan.read", return_value=first),
        ):
            row = scan_sources(
                {"ABC": dict(ir=URL, identity="mapped", cik="1")},
                {"ABC": evidence},
                DAY,
            )["ABC"]
        self.assertEqual(row["status"], "confirmed")
        self.assertEqual(row["candidates"][0]["date"], "2027-01-18")
