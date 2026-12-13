import copy
import unittest
from datetime import date

from quarterly_policy import retain_history, retain_manifest, company_fields
from verified_history import apply_official_records

TODAY = date(2026, 10, 22)


def official(end, quarter, released, eps=1.0):
    return dict(ticker='MSFT', date=released, periodEnd=end, fiscalYear=2026,
                fiscalQuarter=quarter, periodScope='quarter', currency='USD',
                epsGaapDiluted=eps, epsBasis='GAAP diluted', revenue=1000000000,
                releaseSourceUrl='https://www.microsoft.com/investor/release', verifiedAt='2026-10-22')


class QuarterlyPolicyTests(unittest.TestCase):
    def test_every_company_retains_five_newest_without_mutating_input(self):
        rows = [dict(date=f'2026-0{i}-15', quarter=f'legacy {i}') for i in range(1, 7)]
        original = {'ABC': rows, 'NEW': rows[:3]}
        before = copy.deepcopy(original)
        result = retain_history(original, TODAY)
        self.assertEqual([r['date'] for r in result['ABC']], [f'2026-0{i}-15' for i in range(6, 1, -1)])
        self.assertEqual(len(result['NEW']), 3)
        self.assertEqual(original, before)

    def test_period_identity_deduplicates_amendment_but_not_different_same_day_periods(self):
        rows = [dict(date='2026-08-01', periodEnd='2026-06-30', verifiedAt='2026-08-01'),
                dict(date='2026-09-01', periodEnd='2026-06-30', verifiedAt='2026-09-01'),
                dict(date='2026-08-01', periodEnd='2026-03-31', verifiedAt='2026-08-01')]
        result = retain_history({'ABC': rows}, TODAY)['ABC']
        self.assertEqual([r['periodEnd'] for r in result], ['2026-06-30', '2026-03-31'])
        self.assertEqual(result[0]['verifiedAt'], '2026-09-01')

    def test_verified_identity_is_backfilled_but_legacy_fy_remains_unverified(self):
        result = retain_history({'ABC': [dict(date='2026-01-20', quarter='2025 FY'),
            dict(date='2026-05-20', quarter='2026 Q1', verificationStatus='official_verified', periodScope='quarter', periodEnd='2026-03-31')]}, TODAY)['ABC']
        self.assertEqual(result[0]['fiscalYear'], 2026)
        self.assertEqual(result[0]['fiscalQuarter'], 1)
        self.assertNotIn('fiscalQuarter', result[1])
        self.assertEqual(result[1]['verificationStatus'], 'legacy_unverified')

    def test_unverified_duplicate_quarter_labels_are_not_period_evidence(self):
        rows=[dict(date='2026-01-10',quarter='2026 Q1'),dict(date='2026-04-10',quarter='2026 Q1')]
        self.assertEqual(len(retain_history({'ABC':rows},TODAY)['ABC']),2)

    def test_future_records_are_rejected(self):
        with self.assertRaises(ValueError):
            retain_history({'ABC': [dict(date='2027-01-01')]}, TODAY)

    def test_old_seed_replay_does_not_resurrect_sixth_quarter(self):
        rows = [dict(date=f'2026-0{i}-15', quarter=f'legacy {i}') for i in range(1, 7)]
        result = retain_history({'ABC': rows}, TODAY)
        result['ABC'].append(rows[0])
        self.assertEqual(len(retain_history(result, TODAY)['ABC']), 5)
        self.assertEqual(retain_history(result, TODAY)['ABC'][0]['date'], '2026-06-15')

    def test_active_manifest_is_also_limited_to_five_periods(self):
        records = [dict(ticker='ABC', periodEnd=f'2026-0{i}-28', verifiedAt='2026-10-22') for i in range(1, 7)]
        self.assertEqual([r['periodEnd'] for r in retain_manifest(records)], [f'2026-0{i}-28' for i in range(6, 1, -1)])

    def test_unscoped_estimates_clear_for_all_companies_and_old_calls_expire(self):
        c = dict(ticker='ABC', eps='$19.5', revenue='$100B', reportDate='2026-10-01', nextEarningsCallDate='2026-10-01', nextEarningsCallSourceUrl='https://abc.com/call')
        result = company_fields(c, {}, TODAY)
        self.assertEqual(result['eps'], '-')
        self.assertEqual(result['revenue'], '-')
        self.assertIsNone(result['reportDate'])
        self.assertNotIn('nextEarningsCallDate', result)

    def test_partial_reparse_preserves_all_company_verified_values_and_provenance(self):
        r = official('2026-06-30', 4, '2026-07-29')
        h, _ = apply_official_records([{'ticker':'MSFT'}], {}, [r], TODAY)
        second = {**r, 'date':'2026-10-21', 'epsGaapDiluted':None, 'revenue':None,
                  'releaseSourceUrl':'https://www.microsoft.com/investor/restatement'}
        h, added = apply_official_records([{'ticker':'MSFT'}], h, [second], TODAY)
        row = h['MSFT'][0]
        self.assertEqual(added, 0)
        self.assertEqual(row['date'], '2026-07-29')
        self.assertEqual(row['eps_reported'], '$1.00')
        self.assertEqual(row['revenue_reported'], '$1.00B')
        self.assertEqual(row['metricSourceUrl'], r['releaseSourceUrl'])

    def test_old_manifest_cannot_overwrite_later_verified_revision(self):
        r = official('2026-06-30', 4, '2026-07-29')
        h, _ = apply_official_records([{'ticker':'MSFT'}], {}, [r], TODAY)
        h['MSFT'][0]['eps_reported'] = '$8.00'
        r['verifiedAt'] = '2026-09-01'
        result, _ = apply_official_records([{'ticker':'MSFT'}], h, [r], TODAY)
        self.assertEqual(result['MSFT'][0]['eps_reported'], '$8.00')

    def test_nonfinite_financial_values_are_not_accepted(self):
        for value in [float('nan'), float('inf'), -float('inf')]:
            with self.assertRaises(ValueError):
                apply_official_records([{'ticker':'MSFT'}], {}, [official('2026-06-30',4,'2026-07-29',value)], TODAY)

    def test_same_release_day_different_official_periods_are_not_merged(self):
        records=[official('2026-03-31',3,'2026-07-29'),official('2026-06-30',4,'2026-07-29')]
        result, added = apply_official_records([{'ticker':'MSFT'}], {}, records, TODAY)
        self.assertEqual(added,2)
        self.assertEqual(len(result['MSFT']),2)

if __name__ == '__main__':
    unittest.main()

class TrustedWindowTests(unittest.TestCase):
    def test_unverified_later_date_never_evicts_a_fifth_verified_period(self):
        rows=[dict(date=f'2026-0{i}-15',periodEnd=f'2026-0{i}-01',periodScope='quarter',verificationStatus='official_verified',quarter=f'2026 Q{min(i,4)}') for i in range(1,6)]
        rows.append(dict(date='2026-06-15',quarter='legacy pending'))
        result=retain_history({'ABC':rows},TODAY)['ABC']
        self.assertEqual(len(result),5)
        self.assertTrue(all(r['verificationStatus']=='official_verified' for r in result))

class MetricProvenanceTests(unittest.TestCase):
    def test_partial_restatement_tracks_each_numeric_source(self):
        first={**official('2026-06-30',4,'2026-07-29'),'releaseFilingDate':'2026-07-30','releaseAccession':'original'}
        h,_=apply_official_records([{'ticker':'MSFT'}],{},[first],TODAY)
        second={**first,'date':'2026-10-20','epsGaapDiluted':1.5,'revenue':None,
                'releaseSourceUrl':'https://www.microsoft.com/new-release','metricSourceUrl':'https://www.microsoft.com/new-statements',
                'releaseFilingDate':'2026-10-21','releaseAccession':'amendment'}
        h,_=apply_official_records([{'ticker':'MSFT'}],h,[second],TODAY)
        r=h['MSFT'][0]
        self.assertEqual(r['epsSourceUrl'],second['metricSourceUrl'])
        self.assertEqual(r['revenueSourceUrl'],first['releaseSourceUrl'])
        self.assertEqual(r['releaseFilingDate'],first['releaseFilingDate'])
        self.assertEqual(r['releaseAccession'],first['releaseAccession'])


class RecastTests(unittest.TestCase):
    def test_old_fiscal_ends_do_not_displace_recast_quarters(self):
        periods = [('2026-07-01','2026-09-30'), ('2026-04-01','2026-06-30'),
                   ('2026-01-01','2026-03-31'), ('2025-10-01','2025-12-31'),
                   ('2025-07-01','2025-09-30')]
        expected = [end for _, end in periods]
        records = [dict(ticker='FDX', periodStart=start, periodEnd=end, date='2026-10-01',
                        periodScope='quarter', verificationStatus='official_verified')
                   for start, end in periods + [(None, '2026-05-31'), ('2025-12-01','2026-02-28'),
                                                ('2025-08-01','2025-10-31')]]
        self.assertEqual([r['periodEnd'] for r in retain_manifest(records)], expected)
        self.assertEqual([r['periodEnd'] for r in retain_history({'FDX':records})['FDX']], expected)
        newer = dict(records[0], periodStart='2026-10-01', periodEnd='2026-12-31')
        self.assertEqual([r['periodEnd'] for r in retain_manifest(records+[newer])],
                         ['2026-12-31'] + expected[:4])

    def test_same_release_replay_keeps_corrected_calendar_but_allows_new_filings(self):
        from quarterly_policy import merge_manifest_record
        record = dict(official('2026-03-31',1,'2026-04-23'), releaseAccession='release',
                      accessionNumber='first', periodStart='2026-01-01')
        replay = dict(record, fiscalQuarter=2, accessionNumber=None, periodStart=None)
        merged = merge_manifest_record(record, replay)
        self.assertEqual(merged['fiscalQuarter'], 1)
        self.assertEqual(merged['periodStart'], '2026-01-01')
        self.assertEqual(merged['accessionNumber'], 'first')
        amended = merge_manifest_record(record, dict(replay, accessionNumber='new', epsGaapDiluted=2))
        self.assertEqual(amended['epsGaapDiluted'], 2)
        self.assertEqual(amended['accessionNumber'], 'new')

    def test_later_release_cannot_relabel_march_as_june_without_periodic_filing(self):
        from quarterly_policy import merge_manifest_record
        march = dict(official('2026-03-31', 1, '2026-04-23'), ticker='KDP',
                     releaseAccession='april', accessionNumber='march-10q',
                     periodStart='2026-01-01', epsGaapDiluted=0.20, revenue=3976000000)
        june = dict(official('2026-06-30', 2, '2026-08-06'), ticker='KDP')
        candidate = dict(march, date='2026-08-06', releaseAccession='august',
                         fiscalQuarter=2, epsGaapDiluted=None, revenue=None)
        del candidate['accessionNumber']
        merged = merge_manifest_record(march, candidate)
        self.assertEqual(merged, march)
        self.assertEqual(merge_manifest_record(march, dict(candidate, epsGaapDiluted=0.04)), march)
        h, _ = apply_official_records([{'ticker':'KDP'}], {}, [june, merged], TODAY)
        self.assertEqual([r['quarter'] for r in h['KDP']], ['2026 Q2', '2026 Q1'])
