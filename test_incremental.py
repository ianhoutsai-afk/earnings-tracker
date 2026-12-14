import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from zipfile import BadZipFile

import test_official_sync as fixture
from incremental import admit, retry
from official_sync import sync_all
from publication_guard import guard
from scripts.data_snapshot import pack, restore


class IncrementalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        fixture.OfficialSyncTests().setup_root(self.root)
        sync_all(self.root, fixture.TODAY, fixture.fetch, full=True)
        self.before = self.root / 'before'
        self.before.mkdir()
        self.archive = self.root / 'original.zip'
        pack(self.root, self.archive)
        restore(self.archive, self.before)

    def read(self, name):
        return json.loads((self.root / name).read_text())

    def test_same_accessions_skip_documents_and_publication(self):
        calls = []
        def fetch(url):
            calls.append(url)
            return fixture.fetch(url)
        path = self.root / 'historical_data.json'
        stamp = path.stat().st_mtime_ns
        summary = sync_all(self.root, fixture.TODAY + timedelta(days=1), fetch)
        self.assertEqual(summary['unchangedIssuers'], 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(path.stat().st_mtime_ns, stamp)
        self.assertFalse(guard(self.before, self.root))

    def test_full_replay_preserves_verification_dates(self):
        sync_all(self.root, fixture.TODAY + timedelta(days=1), fixture.fetch, full=True)
        self.assertFalse(guard(self.before, self.root))

    def test_changed_filing_reopens_only_relevant_issuer(self):
        def fetch(url):
            if '/submissions/' in url:
                return fixture.fetch(url).replace('26-000002', '26-000003').replace('10-16', '10-17')
            return fixture.fetch(url)
        sync_all(self.root, fixture.TODAY + timedelta(days=1), fetch)
        self.assertTrue(guard(self.before, self.root))
        self.assertTrue(self.read('official_history.json')[0]['accessionNumber'].endswith('000003'))
        with self.assertRaisesRegex(ValueError, 'Large history'):
            guard(self.before, self.root, limit=1)

    def test_conflict_is_quarantined_and_retried(self):
        def conflict(*args, **kwargs):
            row = self.read('official_history.json')[0]
            row['epsGaapDiluted'] = 99
            return [row], dict(parsePending=0, metricPending=0, requestFailures=0)
        with patch('official_sync.check_issuer', conflict):
            result = sync_all(self.root, fixture.TODAY, fixture.fetch, full=True)
        self.assertFalse(result['sourceHealthy'])
        self.assertEqual(self.read('historical_data.json')['ABC'][0]['eps_reported'], '$1.25')
        self.assertEqual(self.read('.sec_cache/audit/changes.json')[0]['action'], 'conflict')
        self.assertIn('ABC', self.read('.sec_cache/audit/retry.json'))
        self.assertTrue(sync_all(self.root, fixture.TODAY, fixture.fetch)['sourceHealthy'])

    def test_only_later_matching_amendment_can_revise(self):
        prior = self.read('official_history.json')[0]
        row = dict(prior, accessionNumber='0000000001-26-000003',
                   filingDate='2026-10-18', epsGaapDiluted=1.30)
        for key in ('secUrl', 'epsSourceUrl', 'metricSourceUrl'):
            row[key] = row[key].replace('26000002/', '26000003/')
        evidence = {row['accessionNumber']: dict(form='10-Q/A', reportDate=row['periodEnd'])}
        self.assertEqual(admit(prior, row, evidence), 'revision')
        self.assertEqual(admit(prior, row, {}), 'conflict')
        self.assertEqual(admit(prior, dict(row, filingDate='2026-10-15'), evidence), 'conflict')

    def test_unrelated_history_edit_is_blocked(self):
        rows = self.read('historical_data.json')
        rows['ABC'][0]['eps_reported'] = '$99.00'
        (self.root / 'historical_data.json').write_text(json.dumps(rows))
        with self.assertRaisesRegex(ValueError, 'No new evidence'):
            guard(self.before, self.root)

    def test_bad_snapshot_leaves_current_data_and_backup_restores(self):
        damaged = self.root / 'bad.zip'
        damaged.write_bytes(self.archive.read_bytes()[:50])
        target = self.root / 'data.json'
        target.write_text('[]')
        with self.assertRaises(BadZipFile):
            restore(damaged, self.root)
        self.assertEqual(target.read_text(), '[]')
        restore(self.archive, self.root)
        pack(self.root, damaged)
        self.assertEqual(damaged.read_bytes(), self.archive.read_bytes())

    def test_interrupted_restore_rolls_back(self):
        target = self.root / 'data.json'
        target.write_text('[]')
        replace = Path.replace
        def interrupt(source, destination):
            if destination.name == 'historical_data.json':
                raise OSError('interrupted')
            return replace(source, destination)
        with patch.object(Path, 'replace', interrupt), self.assertRaises(OSError):
            restore(self.archive, self.root)
        self.assertEqual(target.read_text(), '[]')

    def test_invalid_progress_does_not_skip_recovery(self):
        path = next((self.root / '.sec_cache/official/progress').glob('*.json'))
        path.write_text('{')
        result = sync_all(self.root, fixture.TODAY + timedelta(days=1), fixture.fetch)
        self.assertEqual(result['unchangedIssuers'], 0)
        self.assertTrue(result['sourceHealthy'])

    def test_transient_errors_back_off(self):
        delays = []
        def request():
            if len(delays) < 2:
                raise OSError('Official SEC HTTP 429')
            return 'ok'
        self.assertEqual(retry(request, delays.append), 'ok')
        self.assertEqual(delays, [2, 4])
