import json
import tempfile
import unittest
from pathlib import Path

from support import sample_manifest

from sih_firefox.constants import GECKO_ADDON_ID, GECKO_MIN_VERSION
from sih_firefox.errors import PackageError
from sih_firefox.manifest import (
    ManifestBuilder,
    collect_bridge_matches,
    load_manifest,
    normalize_matches,
    split_match,
)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.manifest = ManifestBuilder().build(sample_manifest())

    def test_background_starts_with_marker_then_shims(self):
        scripts = self.manifest['background']['scripts']
        self.assertEqual(scripts[0], 'firefox/background-marker.js')
        self.assertEqual(scripts[1], 'firefox/compat.js')
        self.assertEqual(scripts[2], 'firefox/dnr-client.js')
        self.assertEqual(scripts[3], 'bundle/js/common.js')
        self.assertIs(self.manifest['background']['persistent'], False)

    def test_chrome_only_dnr_permissions_become_blocking_webrequest(self):
        permissions = self.manifest['permissions']
        self.assertNotIn('declarativeNetRequest', permissions)
        self.assertNotIn('declarativeNetRequestFeedback', permissions)
        self.assertNotIn('background', permissions)
        self.assertIn('webRequest', permissions)
        self.assertIn('webRequestBlocking', permissions)

    def test_gecko_metadata(self):
        gecko = self.manifest['browser_specific_settings']['gecko']
        self.assertEqual(gecko['id'], GECKO_ADDON_ID)
        self.assertEqual(gecko['strict_min_version'], GECKO_MIN_VERSION)
        data = gecko['data_collection_permissions']
        self.assertEqual(set(data['required']),
                         {'personallyIdentifyingInfo', 'browsingActivity',
                          'websiteContent'})
        self.assertEqual(set(data['optional']),
                         {'authenticationInfo', 'technicalAndInteraction'})

    def test_web_accessible_resources_are_scoped_to_bridge_origins(self):
        war = self.manifest['web_accessible_resources'][0]
        self.assertNotIn('<all_urls>', war['matches'])
        self.assertEqual(war['matches'], self.manifest['content_scripts'][0]['matches'])

    def test_bridge_matches_include_externally_connectable(self):
        matches = self.manifest['content_scripts'][0]['matches']
        self.assertIn('https://api.steaminventoryhelper.com/*', matches)
        self.assertIn('*://steamcommunity.com/*', matches)
        self.assertNotIn('https://steamcommunity.com/*', matches)
        self.assertEqual(len(matches), len(set(matches)))

    def test_chrome_content_scripts_are_kept_after_the_bridge(self):
        scripts = self.manifest['content_scripts']
        self.assertEqual(scripts[0]['run_at'], 'document_start')
        self.assertEqual(scripts[1]['world'], 'MAIN')
        self.assertEqual(scripts[2], sample_manifest()['content_scripts'][0])

    def test_builds_manifest_v2(self):
        source = {
            'manifest_version': 2,
            'name': 'Steam inventory helper',
            'version': '1.7.5.3',
            'background': {'scripts': ['js/a.js'], 'persistent': True},
            'permissions': ['storage', 'background', '*://steamcommunity.com/*'],
            'browser_action': {'default_popup': 'html/popup.html'},
            'web_accessible_resources': ['js/*.js'],
            'content_scripts': [{'js': ['js/a.js'], 'matches': ['*://steamcommunity.com/*']}],
            'update_url': 'https://clients2.google.com/service/update2/crx',
        }
        manifest = ManifestBuilder().build(source, background_scripts=('js/a.js',))
        self.assertEqual(manifest['manifest_version'], 2)
        self.assertEqual(manifest['background']['scripts'],
                         ['firefox/compat.js', 'js/a.js'])
        self.assertEqual(manifest['content_scripts'][0]['js'],
                         ['firefox/compat.js', 'js/a.js'])
        self.assertTrue(manifest['background']['persistent'])
        self.assertNotIn('background', manifest['permissions'])
        self.assertNotIn('update_url', manifest)
        self.assertEqual(manifest['browser_action']['default_popup'],
                         'html/popup.html')
        self.assertIn('gecko', manifest['browser_specific_settings'])

    def test_rejects_unsupported_manifest_version(self):
        with self.assertRaises(PackageError):
            ManifestBuilder().build({'manifest_version': 1, 'version': '1.0'})

    def test_write_is_deterministic(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / 'manifest.json'
            ManifestBuilder().write(sample_manifest(), target)
            first = target.read_bytes()
            ManifestBuilder().write(sample_manifest(), target)
            second = target.read_bytes()
        self.assertEqual(first, second)
        self.assertTrue(first.endswith(b'\n'))
        self.assertEqual(json.loads(first), json.loads(second))

    def test_load_manifest_errors(self):
        with tempfile.TemporaryDirectory() as temporary:
            missing = Path(temporary) / 'manifest.json'
            with self.assertRaises(PackageError):
                load_manifest(missing)
            missing.write_text('{bad', encoding='utf-8')
            with self.assertRaises(PackageError):
                load_manifest(missing)


class MatchTests(unittest.TestCase):
    def test_split_match(self):
        self.assertEqual(split_match('*://steamcommunity.com/*'),
                         ('*', 'steamcommunity.com', '/*'))
        self.assertEqual(split_match('https://sih.app'), ('https', 'sih.app', '/*'))
        self.assertIsNone(split_match('not a pattern'))

    def test_normalize_removes_duplicates_and_scheme_variants(self):
        result = normalize_matches([
            '*://a.example/*', 'https://a.example/*', '*://a.example/*',
            'http://b.example/x', 'https://b.example/x', 'https://*.c.example/*',
        ])
        self.assertEqual(result, ['*://a.example/*', 'http://b.example/x',
                                  'https://b.example/x', 'https://*.c.example/*'])

    def test_collect_bridge_matches_adds_fallbacks(self):
        matches = collect_bridge_matches(sample_manifest())
        self.assertIn('https://*.steaminventoryhelper.com/*', matches)
        self.assertIn('https://*.sih.app/*', matches)
        self.assertIn('https://*.sihrep.com/*', matches)
        self.assertEqual(len(matches), len(set(matches)))


if __name__ == '__main__':
    unittest.main()
