from datetime import date
from unittest import TestCase
from official_events import parse_expected_release

DAY = date(2026, 12, 19)


class InvestorEventTests(TestCase):
    def test_two_time_zones_before_release_date(self):
        text = (
            "We will release fourth quarter 2026 earnings at approximately "
            "6:00 a.m. Central time (7:00 a.m. Eastern time)"
        )
        event = parse_expected_release(text + " on Thursday, January 28, 2027.", DAY)
        self.assertEqual(event["date"], "2027-01-28")
        self.assertIsNone(event["bmo_amc"])
        self.assertIsNone(
            parse_expected_release(text + ". We meet on January 28, 2027.", DAY)
        )
        self.assertIsNone(
            parse_expected_release(text + " with a webcast on January 28, 2027.", DAY)
        )

    def test_dates_bound_to_release_not_quarter_end_or_call(self):
        for text, day, session in [
            (
                "We will report quarterly results for the quarter ended December 31, 2026 on January 21st, 2027 after the market closes.",
                "2027-01-21",
                "AMC",
            ),
            (
                "It is scheduled to release financial results for the year ended December 31, 2026, on February 1, 2027 before the financial markets open.",
                "2027-02-01",
                "BMO",
            ),
            (
                "We will announce fourth quarter and full-year financial results on January 15, 2027.",
                "2027-01-15",
                None,
            ),
            (
                "We will host a call on February 2, 2027. Financial results will be released on February 1, 2027.",
                "2027-02-01",
                None,
            ),
            (
                "Next Quarterly Earnings Release Friday, January 15, 2027",
                "2027-01-15",
                None,
            ),
            (
                "Upcoming Events Feb 23, 2027 Q4 2026 Example Earnings Release View all",
                "2027-02-23",
                None,
            ),
            (
                "Q2 Fiscal 2027 Earnings Release & Conference Call February 3, 2027 9am ET",
                "2027-02-03",
                None,
            ),
            (
                "<table><tr><td>Earnings Release</td><td>2027-03-10</td></tr></table>",
                "2027-03-10",
                None,
            ),
            (
                "We will post fiscal 2026 quarterly results and business outlook on our website on January 21st, 2027.",
                "2027-01-21",
                None,
            ),
        ]:
            with self.subTest(text=text):
                event = parse_expected_release(text, DAY)
                self.assertIsNotNone(event)
                self.assertEqual((event["date"], event["bmo_amc"]), (day, session))

    def test_no_inference_from_date_like_text(self):
        for text in [
            "We will report earnings for the year ended December 31, 2026.",
            "The earnings release conference call is on January 6, 2027.",
            "Earnings release date is tentative. January 4, 2027",
            "Upcoming Events January 5, 2027 Q4 Earnings Release Conference Call",
            "Upcoming Events January 5, 2027 Q4 Earnings Call",
            "We expect to release financial results on February 4, 2027.",
            "We will announce our earnings conference call on February 4, 2027.",
            "We will release results of a clinical trial on February 4, 2027.",
            "We will announce preliminary earnings on February 4, 2027.",
            "We will publish financial results on February 30, 2027.",
            "We will announce quarterly results on February 4.",
            "Estimated Earnings Release January 21, 2027",
            "Dividend payment on January 23, 2027. Q4 results conference call.",
            "We will announce financial results on January 23, 2027 or January 24, 2027.",
            "We will report earnings on January 23, 2027. We have postponed the earnings release.",
        ]:
            with self.subTest(text=text):
                self.assertIsNone(parse_expected_release(text, DAY))

    def test_schedules_are_distinct_from_conflicting_dates(self):
        text = "Q1 Fiscal 2027 Earnings Release January 18, 2027 Q2 Fiscal 2027 Earnings Release April 22, 2027"
        self.assertEqual(parse_expected_release(text, DAY)["date"], "2027-01-18")
        self.assertIsNone(parse_expected_release(text.replace("Q2", "Q1"), DAY))
        self.assertIsNone(
            parse_expected_release(
                "Q1 2027 – April 22, 2027 at 9 am ET. Conference calls.", DAY
            )
        )

    def test_unrelated_price_delay_and_different_event_days(self):
        body = "Stock quote delayed 20 minutes. Earnings. We will report quarterly earnings on January 25, 2027. We will host an earnings call on January 26, 2027."
        self.assertEqual(parse_expected_release(body, DAY)["date"], "2027-01-25")
        self.assertIsNone(
            parse_expected_release(
                "We will host a call on January 25, 2027. Financial results will be released before market open on January 26.",
                DAY,
            )
        )

    def test_another_year(self):
        event = parse_expected_release(
            "Example will release third quarter results on October 22nd, 2029 after market close.",
            date(2029, 9, 1),
        )
        self.assertEqual(event["date"], "2029-10-22")
        self.assertEqual(event["bmo_amc"], "AMC")
