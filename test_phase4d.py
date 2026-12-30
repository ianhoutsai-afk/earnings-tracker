from unittest import TestCase
from unittest.mock import Mock, patch
from datetime import date
from phase4d import combine, inspect_sec
from release_dates import refresh

DAY = date(2026, 12, 30)
V = dict(identity="mapped", cik="1")
EVENT = dict(
    date="2027-01-15",
    sourceUrl="https://ir.example.org",
    period="2026Q4",
    bmo_amc="AMC",
)
IR = dict(status="confirmed", candidates=[EVENT])
NONE = dict(status="unavailable")
SEC = dict(status="confirmed", event=dict(EVENT, sourceUrl="https://www.sec.gov/a"))


class Phase4D(TestCase):
    def test_fallback(self):
        self.assertEqual(combine(V, NONE, {}, SEC)["origin"], "sec")
        self.assertEqual(
            combine(V, NONE, IR, dict(status="failed"))["origin"], "tracked"
        )
        self.assertIsNone(combine(V, NONE, {}, dict(status="failed"), EVENT)["date"])
        self.assertIsNone(combine(dict(V, identity="unknown"), IR, {}, SEC)["date"])

    def test_failed_sec_keeps_ir(self):
        rows = [dict(ticker="ABC")]
        refresh(rows, {"ABC": V}, DAY, Mock(side_effect=OSError()), ir={"ABC": IR})
        self.assertEqual(rows[0]["reportDate"], EVENT["date"])

    def test_conflict(self):
        other = dict(SEC, event=dict(EVENT, date="2027-01-16"))
        self.assertEqual(combine(V, IR, {}, other)["status"], "conflict")
        self.assertIsNone(combine(V, IR, dict(status="uncertain"), SEC)["date"])
        self.assertIsNone(
            combine(V, IR, {}, dict(SEC, event=dict(EVENT, bmo_amc="BMO")))["bmo_amc"]
        )

    def test_date_comparison(self):
        old = dict(EVENT, date="2027-01-13")
        self.assertEqual(
            combine(V, IR, {}, SEC, old)["change"], "same_period_date_changed"
        )
        self.assertEqual(
            combine(V, IR, {}, SEC, dict(old, period="2026Q3"))["change"],
            "date_difference_review",
        )

    def test_sec_identity(self):
        self.assertEqual(
            inspect_sec("0000000001", lambda url: '{"cik":2}', DAY)["status"], "failed"
        )
