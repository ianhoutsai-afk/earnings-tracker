from datetime import date, timedelta
from unittest import TestCase

from scripts.date_changes import track


class DateChanges(TestCase):
    today = date(2026, 12, 19)
    old = dict(ticker='ABC', reportDate='2027-01-19', latestPublishedQuarter='2026 Q3',
               latestPublishedDate='2026-10-18', reportDateSource='third_party_estimate')

    def compare(self, **fields):
        return track([self.old], [{**self.old, **fields}], self.today)[0].get('dateChange')

    def test_only_schedule_changes(self):
        for patch in [dict(reportDate=None), dict(reportDate='2026-12-18'),
                      dict(reportDate='2027-04-20'), dict(nextEarningsCallDate='2027-01-21'),
                      dict(reportDateSource='official'), dict(reportDate='2027-01-22', tickerIdentityStatus='historical_alias'),
                      dict(reportDate='2027-01-21', latestPublishedQuarter='2026 Q4')]:
            self.assertIsNone(self.compare(**patch))

    def test_latest_change_and_expiry(self):
        new = dict(self.old, reportDate='2027-01-21', reportDateSource='official', reportDateSourceUrl='https://example.org')
        first = track([self.old], [new], self.today)[0]
        self.assertEqual(first['dateChange'], {'from':'2027-01-19', 'to':'2027-01-21',
                                               'seen':'2026-12-19', 'wasOfficial':False})
        self.assertEqual(track([first], [dict(first)], self.today + timedelta(days=13))[0], first)
        self.assertNotIn('dateChange', track([first], [dict(first)], self.today + timedelta(days=14))[0])
        second = track([first], [dict(first, reportDate='2027-01-20')], self.today)[0]
        self.assertTrue(second['dateChange']['wasOfficial'])
        self.assertEqual(second['dateChange']['from'], '2027-01-21')
