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

    def test_history_cik_expiry_and_same_day(self):
        import phase4d as p
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as d, patch.object(p, "OUT", Path(d)), patch.object(
            p, "TODAY", DAY
        ), patch.object(p, "SOURCES", {"ABC": V}):
            valid = dict(EVENT, cik="1", status="confirmed")
            for row in (
                dict(valid, cik="2"),
                dict(valid, date="2026-12-01"),
                dict(valid, status="failed"),
            ):
                p.save("combined", dict(day="2026-12-29", rows={"ABC": row}))
                self.assertFalse(p.history())
            p.save("combined", dict(day="2026-12-29", rows={"ABC": valid}))
            self.assertEqual(p.history()["ABC"], dict(valid, observedOn="2026-12-29"))
            p.save("combined", dict(day=DAY.isoformat(), rows={"ABC": valid}))
            self.assertFalse(p.history())

    def test_no_contact_no_request(self):
        import phase4d as p

        with patch.dict(p.os.environ, {}, clear=True), patch.object(
            p, "paced_sec"
        ) as call, patch.object(p, "save") as store:
            # Don't turn the simulated missing contact into an Actions warning.
            with patch("builtins.print") as output:
                p.sec()
            self.assertTrue(
                any(
                    str(c.args[0]).startswith("::warning::")
                    for c in output.call_args_list
                )
            )
            call.assert_not_called()
            self.assertTrue(
                all(
                    r["status"] == "not_configured"
                    for r in store.call_args.args[1]["rows"].values()
                )
            )

    def test_report_page_header_is_not_a_future_notice(self):
        from release_dates import resolve

        heading = "Page 1 of 11 2Q26 Earnings Release July 27, 2026 Financial Exhibits"
        self.assertEqual(
            resolve([("url", heading)], date(2026, 7, 27)), ("not_found", None)
        )
        notice = "We will release our quarterly financial results prior to market open on Monday, February 2, 2026."
        self.assertEqual(
            resolve([("url", notice)], date(2026, 1, 13))[1]["bmo_amc"], "BMO"
        )
