import json
from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import Mock

from release_dates import refresh, resolve
from test_official_sync import SUBMISSIONS, fetch

DAY = date(2026, 10, 29)
NOTICE = "Example will release its fiscal 2027 second quarter results on Wednesday, November 4, 2026."


class ReleaseDates(TestCase):
    def test_daily_issuer_check_includes_attachments_and_share_classes(self):
        def get(url):
            if "/submissions/" in url:
                return json.dumps(dict(SUBMISSIONS, cik=1))
            if url.endswith("ex991.htm"):
                return NOTICE
            return fetch(url)

        source = Mock(side_effect=get)
        rows = [dict(ticker=t) for t in ("A", "B")]
        mapping = {t: dict(cik="1") for t in ("A", "B")}
        self.assertEqual(refresh(rows, mapping, DAY, source), 1)
        self.assertEqual(source.call_count, 3)
        for row in rows:
            self.assertEqual(row["reportDate"], "2026-11-04")
            self.assertTrue(row["reportDateSourceUrl"].endswith("/ex991.htm"))
            self.assertEqual(row["reportDateSource"], "official")
            self.assertIsNone(row["bmo_amc"])
        self.assertEqual(refresh(rows, mapping, DAY, source), 0)
        self.assertEqual(source.call_count, 3)
        self.assertEqual(refresh(rows, mapping, DAY + timedelta(days=1), source), 1)
        self.assertEqual(source.call_count, 6)

    def test_ambiguity_and_withdrawal(self):
        for text in (
            "Provisional financial calendar. Results November 4, 2026 with call at 8:30",
            "Example will announce tentative quarterly results on November 4, 2026.",
            "Provisional schedule: Example will report earnings on November 4, 2026.",
            "Example will report earnings for November 4, 2026.",
            "Example will report earnings by November 4, 2026.",
            "Example will release financial results on November 4, 2026 (subject to change).",
            "Example will release earnings call details on November 4, 2026.",
            "Example will report quarterly results for the period ending November 4, 2026.",
            "Example will host its earnings call on November 4, 2026.",
        ):
            self.assertIsNone(resolve([("url", text)], DAY)[1], text)
        self.assertEqual(
            resolve([("a", NOTICE), ("b", NOTICE.replace("4,", "5,"))], DAY),
            ("conflict", None),
        )
        self.assertEqual(
            resolve([("a", NOTICE), ("b", "We postponed our earnings release.")], DAY),
            ("uncertain", None),
        )

    def test_failed_or_missing_sources_clear_dates(self):
        rows = [
            dict(
                ticker=t,
                reportDate="2026-11-04",
                reportDateSource="official",
                reportDateSourceUrl="https://example.org",
                bmo_amc="AMC",
            )
            for t in ("A", "B")
        ]
        refresh(rows, {"A": {"cik": "1"}}, DAY, Mock(side_effect=OSError()))
        self.assertEqual(
            [r["releaseCheck"] for r in rows], ["failed", "missing_mapping"]
        )
        for row in rows:
            for key in (
                "reportDate",
                "reportDateSource",
                "reportDateSourceUrl",
                "bmo_amc",
            ):
                self.assertIsNone(row[key])

    def test_all_tracked_symbols_participate_in_daily_pass(self):
        from pathlib import Path

        rows = json.loads(Path("data.json").read_text())
        mapping = json.loads(Path("sp500_mapping.json").read_text())
        for row in rows:
            row.pop("releaseCheckedOn", None)

        def get(url):
            cik = int(url.split("CIK")[1].split(".")[0])
            return json.dumps(dict(cik=cik, filings=dict(recent=dict(form=["10-Q"]))))

        source = Mock(side_effect=get)
        count = refresh(rows, mapping, DAY, source, news=lambda url: NOTICE)
        self.assertEqual(count, len({int(mapping[r["ticker"]]["cik"]) for r in rows}))
        self.assertEqual(source.call_count, count)
        self.assertTrue(all(r["releaseCheckedOn"] == DAY.isoformat() for r in rows))
        self.assertTrue(
            all(r["reportDate"] is None for r in rows if r["ticker"] != "CAG")
        )
