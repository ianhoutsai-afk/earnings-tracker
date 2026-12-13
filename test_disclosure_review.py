import unittest
from disclosure_review import review_disclosures
from quarterly_policy import merge_manifest_record


class DisclosureTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(periodEnd='2025-09-30', accessionNumber='0002041610-25-000044',
                        periodScope='quarter', currency='USD', verificationStatus='official_verified',
                        eps_reported='-', revenue_reported='-', metricNote={'en':'Split', 'zh-TW':'分段'})
        self.status = dict(status='official_parse_pending', parsePending=0, requestFailures=0,
                           officialQuarterCount=5, metricsVerifiedQuarterCount=4, metricPending=1)

    def review(self):
        review_disclosures('PSKY', [self.row] + [{} for _ in range(4)], self.status)

    def test_split_period_does_not_inflate_coverage(self):
        self.review()
        self.assertEqual(self.status['status'], 'official_disclosure_limited')
        self.assertEqual(self.status['reviewedGaps'], {'2025-09-30':'splitPeriod'})
        self.assertEqual(self.status['metricsVerifiedQuarterCount'], 4)
        self.row['revenue_reported'] = '$1.00B'
        self.review()
        self.assertNotIn('reviewedGaps', self.status)
        self.assertEqual(self.status['status'], 'official_parse_pending')

    def test_amendment_needs_review(self):
        self.review()
        self.row['accessionNumber'] = 'new'
        self.review()
        self.assertNotIn('reviewedGaps', self.status)

    def test_failures_and_unrelated_pending_work_take_precedence(self):
        for change in [dict(status='official_source_failed'), dict(parsePending=1),
                       dict(metricPending=2), dict(metricsVerifiedQuarterCount=3)]:
            status = {**self.status, **change}
            review_disclosures('PSKY', [self.row] + [{} for _ in range(4)], status)
            self.assertEqual(status['status'], change.get('status','official_parse_pending'))

    def test_rescan_keeps_evidence_until_new_figures_arrive(self):
        incoming = dict(ticker='PSKY', periodEnd=self.row['periodEnd'], releaseSourceUrl='source',
                        accessionNumber=self.row['accessionNumber'], epsGaapDiluted=None, revenue=None)
        prior = dict(incoming, metricNote=self.row['metricNote'])
        self.assertEqual(merge_manifest_record(prior, incoming)['metricNote'], prior['metricNote'])
        self.assertNotIn('metricNote', merge_manifest_record(prior, dict(incoming, epsGaapDiluted=0)))

    def test_complete_figures_retire_review(self):
        self.review()
        self.row.update(eps_reported='$0.00', revenue_reported='$1.00B')
        self.status.update(metricsVerifiedQuarterCount=5, metricPending=0)
        self.review()
        self.assertNotIn('reviewedGaps', self.status)
        self.assertEqual(self.status['status'], 'official_source_checked')

    def test_reference_needs_matching_source_and_is_removed_on_revision(self):
        self.row['secUrl'] = 'https://www.sec.gov/Archives/edgar/data/2041610/000204161025000044/psky-20250930.htm'
        self.review()
        ref = self.status['metricReferences']['2025-09-30']
        self.assertEqual(ref['predecessor']['eps'], -0.36)
        self.assertEqual(ref['successor']['eps'], -0.01)
        self.assertEqual(ref['proFormaRevenue'], 6714000000)
        self.row['secUrl'] = self.row['secUrl'].replace('000044', '000045')
        self.review()
        self.assertNotIn('metricReferences', self.status)
