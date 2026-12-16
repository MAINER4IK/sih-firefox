import json
import tempfile
import unittest
from pathlib import Path

from support import ROOT  # noqa: F401

from sih_firefox.crx.history import (
    KNOWN_VERSIONS,
    STATUS_FAILED,
    STATUS_PORTED,
    STATUS_UNAVAILABLE,
    HistoryCatalog,
    VersionRecord,
)


class CatalogTests(unittest.TestCase):
    def test_known_versions_are_the_requested_ones(self):
        self.assertEqual(KNOWN_VERSIONS[0], '2.15.2')
        self.assertEqual(KNOWN_VERSIONS[1], '2.15.1')
        self.assertEqual(KNOWN_VERSIONS[2], '2.15.0')
        for version in ('2.14.10', '2.11.10', '2.11.9', '2.10.6', '2.10.2',
                        '2.10.0', '2.9.23', '2.9.22', '2.9.21', '2.9.20',
                        '2.9.19', '2.9.18', '2.9.17', '2.9.16', '2.9.14'):
            self.assertIn(version, KNOWN_VERSIONS)

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as temporary:
            catalog = HistoryCatalog(Path(temporary) / 'history.json')
            record = VersionRecord(
                version='2.14.10',
                status=STATUS_PORTED,
                sha256='a' * 64,
                size=123,
                source='crx4chrome',
                downloaded_at='2026-12-14T00:00:00+00:00',
                analysis={'ok': True},
                build={'ok': True, 'files': 10},
            )
            catalog.save([record])
            loaded = catalog.get('2.14.10')
            self.assertEqual(loaded.sha256, record.sha256)
            self.assertEqual(loaded.size, 123)
            self.assertEqual(loaded.analysis, {'ok': True})
            self.assertEqual(loaded.build, {'ok': True, 'files': 10})
            data = json.loads(catalog.path.read_text(encoding='utf-8'))
            self.assertEqual(data['schema'], 1)
            self.assertEqual(data['extension']['id'],
                             'cmeakgjggjdlcpncigglobpjbkabhmjl')
            self.assertEqual(data['versions'][0]['version'], '2.14.10')

    def test_upsert_replaces_and_sorts_newest_first(self):
        with tempfile.TemporaryDirectory() as temporary:
            catalog = HistoryCatalog(Path(temporary) / 'history.json')
            catalog.upsert(VersionRecord(version='2.9.14', status=STATUS_UNAVAILABLE))
            catalog.upsert(VersionRecord(version='2.15.0', status=STATUS_PORTED))
            catalog.upsert(VersionRecord(version='2.9.14', status=STATUS_FAILED,
                                         notes=['retried']))
            records = catalog.load()
            self.assertEqual([record.version for record in records],
                             ['2.15.0', '2.9.14'])
            self.assertEqual(records[1].status, STATUS_FAILED)
            self.assertEqual(records[1].notes, ['retried'])

    def test_unavailable_versions_are_recorded_honestly(self):
        record = VersionRecord(version='2.9.13', status=STATUS_UNAVAILABLE)
        record.add_note('HTTP 404 for every source')
        record.add_note('HTTP 404 for every source')
        self.assertEqual(record.notes, ['HTTP 404 for every source'])
        self.assertEqual(record.to_dict()['status'], 'unavailable')

    def test_missing_catalog_is_empty(self):
        with tempfile.TemporaryDirectory() as temporary:
            catalog = HistoryCatalog(Path(temporary) / 'nope.json')
            self.assertEqual(catalog.load(), [])


if __name__ == '__main__':
    unittest.main()
