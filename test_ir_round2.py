from datetime import date
from unittest import TestCase
from unittest.mock import patch
from ir_transport import retry_at, validators
from ir_pdf import calendar_text
from ir_media import enrich
from ir_diagnostics import explain
from official_events import parse_expected_release

DAY = date(2026, 12, 30)
URL = "https://example.org"
ROOT = dict(url=URL, final=URL, status="200", links=[], text="IR", dynamic=True)
V = dict(cik="1", identity="mapped", ir=URL, entrypoints={"news": URL + "/news"})


class RoundTwo(TestCase):
    def test_limits(self):
        with patch("ir_transport.time.time", return_value=100):
            self.assertEqual(retry_at("60"), 160)
            self.assertEqual(retry_at("Thu, 01 Jan 1970 00:03:00 GMT"), 180)
            self.assertEqual(retry_at("invalid"), 3700)
        self.assertEqual(
            validators({"etag": "abc", "modified": "yesterday"}),
            {"If-None-Match": "abc", "If-Modified-Since": "yesterday"},
        )

    def test_calendar(self):
        for row in [
            "January 28, 2027 | Q4 2026 Financial Results Release",
            "Q4 2026 Earnings Release January 28, 2027",
        ]:
            event = parse_expected_release(
                calendar_text(
                    "Financial calendar\n" + row + "\nConference Call January 29, 2027"
                ),
                DAY,
            )
            self.assertEqual(event["date"], "2027-01-28")
        for line in [
            "Q4 2026 Earnings Release\nJanuary 29, 2027",
            "Q4 2026 Earnings Call January 29, 2027",
            "Q4 2026 Earnings Release January 28, 2027\nDates subject to change",
            "January 29, 2027 | Q4 2026 Earnings Release (tentative)",
        ]:
            self.assertIsNone(
                parse_expected_release(
                    calendar_text("Financial calendar\n" + line), DAY
                )
            )

    def test_feeds_without_root(self):
        calls = []
        feed = URL + "/rss"
        enrich(
            {"A": dict(V, feeds=[feed, "https://other.example/rss"])},
            {"A": [dict(ROOT, status="403")]},
            DAY,
            calls.extend,
            lambda u: dict(ROOT, url=u, kind="feed"),
            lambda _: {},
        )
        self.assertEqual(calls, [feed])

    def test_prefer_news_share_identical_render_and_fallback(self):
        calls = []

        def render(targets):
            calls.extend(url for url, h in targets.values())
            return {
                t: dict(
                    ROOT,
                    url=u,
                    status="render_TimeoutError" if u != URL else "200",
                    kind="dynamic",
                )
                for t, (u, h) in targets.items()
            }

        pages = [ROOT, dict(ROOT, url=URL + "/news", final=URL + "/news")]
        r = enrich(
            {"A": V, "B": V},
            {"A": pages, "B": pages},
            DAY,
            list,
            lambda _: None,
            render,
        )
        self.assertEqual(calls, [URL + "/news", URL])
        self.assertEqual(len(r["B"]), 2)

    def test_failure_reasons(self):
        for code, reason in [
            ("429", "rate_limited"),
            ("403", "access_denied"),
            ("ConnectionError", "connection_failed"),
            ("render_TimeoutError", "render_failed"),
        ]:
            row = dict(status="unavailable", failures={URL: code})
            explain(row, {}, [], set())
            self.assertEqual(row["reason"], reason)

    def test_compact_release_schedule(self):
        prefix = "We will issue our 2025 and 2026 quarterly financial results via press release at approximately 8 a.m. (ET) on the following dates: "
        body = "3Q26 – Tuesday, October 13, 2026 4Q26 – Thursday, January 14, 2027"
        event = parse_expected_release(prefix + body, DAY, include_period=True)
        self.assertEqual(event["date"], "2027-01-14")
        self.assertEqual(event["period"], "2026Q4")
        for text in [
            prefix + body + " (tentative)",
            prefix + body + " or January 15, 2027",
            prefix + body[:-6],
            "Quarterly conference calls: " + body,
            prefix + body + " Dates subject to change.",
        ]:
            self.assertIsNone(parse_expected_release(text, DAY))

    def test_429_retry_only_once_after_cooldown(self):
        import ir_scan
        from tempfile import TemporaryDirectory
        from pathlib import Path

        with TemporaryDirectory() as tmp, patch(
            "ir_scan.CACHE", Path(tmp) / "day"
        ), patch("ir_scan.pace"), patch("ir_scan.time.time") as clock, patch(
            "ir_scan.fetch_once", return_value=dict(ROOT, status="429", retryAt=200)
        ) as fetch:
            ir_scan.CACHE.mkdir()
            clock.return_value = 100
            ir_scan.fetch(URL)
            ir_scan.fetch(URL)
            self.assertEqual(fetch.call_count, 1)
            clock.return_value = 201
            ir_scan.fetch(URL)
            ir_scan.fetch(URL)
            self.assertEqual(fetch.call_count, 2)

    def test_stop_render_on_denial(self):
        pages = [ROOT, dict(ROOT, url=URL + "/news", final=URL + "/news")]
        with patch(
            "ir_browser.render",
            return_value={"A": dict(ROOT, status="render_http_403", kind="dynamic")},
        ) as render:
            enrich({"A": V}, {"A": pages}, DAY, list, lambda _: None, render)
            render.assert_called_once()

    def test_304_requires_previous_success(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import gzip, json
        from ir_transport import previous

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "2026-12-29" / "page.gz"
            path.parent.mkdir()
            for status in ("403", "200"):
                row = dict(ROOT, version=2, status=status, etag="test")
                path.write_bytes(gzip.compress(json.dumps(row).encode()))
                self.assertEqual(
                    previous(Path(tmp) / "2026-12-30" / path.name),
                    row if status == "200" else {},
                )
