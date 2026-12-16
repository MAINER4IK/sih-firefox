import json
import tempfile
import unittest
from pathlib import Path

from support import (
    APP_JS,
    ASSETS,
    make_paths,
    sha256_bytes,
    synthetic_source,
    write_tree,
)

from sih_firefox.builder import PortBuilder
from sih_firefox.errors import PackageError
from sih_firefox.log import silent_logger


class BuildTests(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory()
        self.root = Path(self._temporary.name)
        self.source = synthetic_source(self.root / 'chrome-src')
        self.output = self.root / 'firefox-ext'

    def tearDown(self):
        self._temporary.cleanup()

    def build(self, **kwargs):
        paths = make_paths(self.root, kwargs.pop('source', self.source),
                           kwargs.pop('output', self.output))
        return PortBuilder(logger=silent_logger()).build(paths, **kwargs)

    def test_synthetic_package_ports_cleanly(self):
        result = self.build()
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(str(result.version), '2.15.0')
        self.assertEqual(result.errors, ())
        for patch_id in (
                'js.extension-urls', 'js.geturl', 'js.messaging-id',
                'js.background-hooks', 'js.prelude',
                'assets.fetch-through-background', 'sda.import-diagnostics',
                'css.extension-urls', 'html.compat-shim'):
            outcome = result.patches.outcome(patch_id)
            self.assertIsNotNone(outcome, patch_id)
            self.assertGreater(outcome.matches, 0, patch_id)
        self.assertGreaterEqual(result.stats.files, 8)

    def test_manifest_is_written_and_valid(self):
        result = self.build()
        manifest = json.loads((self.output / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest, result.manifest)
        self.assertEqual(manifest['version'], '2.15.0')
        self.assertEqual(manifest['background']['scripts'][0],
                         'firefox/background-marker.js')

    def test_shims_are_copied_byte_for_byte(self):
        self.build()
        for name in ('background-marker.js', 'compat.js', 'dnr-client.js',
                     'bridge-isolated.js', 'bridge-page.js'):
            built = (self.output / 'firefox' / name).read_bytes()
            self.assertEqual(sha256_bytes(built),
                             sha256_bytes((ASSETS / name).read_bytes()), name)

    def test_chrome_only_root_files_are_not_copied(self):
        write_tree(self.source, {
            'service-worker.js': 'self.addEventListener("install",()=>{});',
            'rules.json': '[]',
            '_metadata/verified_contents.json': '{}',
        })
        self.build()
        for name in ('service-worker.js', 'rules.json', '_metadata'):
            self.assertFalse((self.output / name).exists(), name)

    def test_missing_required_patch_breaks_the_build(self):
        (self.source / 'js' / 'app.js').write_text(
            APP_JS.replace('text:n("sda.status_messages.import_failed")\n', ''),
            encoding='utf-8')
        result = self.build()
        self.assertFalse(result.ok)
        self.assertEqual(result.patches.outcome('sda.import-diagnostics').matches, 0)
        self.assertTrue(any('sda.import-diagnostics' in error
                            for error in result.errors), result.errors)

    def test_manifest_v2_package_ports_with_the_mv2_profile(self):
        source = self.root / 'mv2'
        write_tree(source, {
            'manifest.json': json.dumps({
                'manifest_version': 2,
                'name': 'Steam inventory helper',
                'version': '1.7.5.3',
                'background': {'scripts': ['js/bg.js'], 'persistent': True},
                'permissions': ['storage', 'background'],
                'content_scripts': [{'js': ['js/bg.js'],
                                     'matches': ['*://steamcommunity.com/*']}],
            }),
            'js/bg.js': ("var u = chrome.runtime.getURL('assets/x');\n"
                         '//# sourceMappingURL=missing.map\n'),
        })
        result = self.build(source=source, output=self.root / 'mv2-out')
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(result.manifest['manifest_version'], 2)
        self.assertEqual(result.manifest['background']['scripts'],
                         ['firefox/compat.js', 'js/bg.js'])
        self.assertEqual(result.manifest['content_scripts'][0]['js'],
                         ['firefox/compat.js', 'js/bg.js'])
        self.assertTrue((self.root / 'mv2-out' / 'firefox' / 'compat.js').is_file())

    def test_background_scripts_follow_the_service_worker(self):
        source = synthetic_source(self.root / 'old-background', version='2.3.3')
        (source / 'bundleAngular' / 'backgroundAngular.js').unlink()
        write_tree(source, {
            'service-worker.js':
                "importScripts('bundle/js/common.js', 'bundle/js/background.js');",
        })
        result = self.build(source=source, output=self.root / 'old-background-out')
        self.assertTrue(result.ok, result.errors)
        scripts = result.manifest['background']['scripts']
        self.assertIn('bundle/js/common.js', scripts)
        self.assertIn('bundle/js/background.js', scripts)
        self.assertNotIn('bundleAngular/backgroundAngular.js', scripts)

    def test_third_party_extension_url_is_not_a_port_leftover(self):
        write_tree(self.source, {
            'js/steamdb.js': (
                'var id="chrome-extension://kdbmhfkmnlmbkgbabkdealhhbfhlmmon";'),
        })
        result = self.build()
        self.assertTrue(result.ok, result.errors)
        self.assertIn(('js/steamdb.js', 1), result.leftovers)

    def test_leftover_chrome_extension_url_breaks_the_build(self):
        write_tree(self.source, {
            'js/leftover.js': 'var u="chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/x";',
        })
        result = self.build()
        self.assertFalse(result.ok)
        self.assertTrue(any('js/leftover.js' in error for error in result.errors),
                        result.errors)

    def test_build_is_deterministic(self):
        first = self.build(output=self.root / 'one')
        second = self.build(output=self.root / 'two')
        self.assertTrue(first.ok and second.ok)

        def hashes(directory):
            result = {}
            for path in sorted(directory.rglob('*')):
                if path.is_file():
                    result[path.relative_to(directory).as_posix()] = sha256_bytes(
                        path.read_bytes())
            return result

        self.assertEqual(hashes(self.root / 'one'), hashes(self.root / 'two'))

    def test_missing_source_is_reported(self):
        with self.assertRaises(PackageError):
            self.build(source=self.root / 'nope')

    def test_missing_shims_are_reported(self):
        empty = self.root / 'empty-assets'
        empty.mkdir()
        paths = make_paths(self.root, self.source, self.output)
        from sih_firefox.paths import PackagePaths
        broken = PackagePaths.create(
            root=self.root, source_dir=self.source, output_dir=self.output,
            assets_dir=empty)
        with self.assertRaises(PackageError):
            PortBuilder(logger=silent_logger()).build(broken)

    def test_older_version_uses_the_legacy_profile(self):
        source = synthetic_source(self.root / 'legacy', version='2.14.10')
        result = self.build(source=source, output=self.root / 'legacy-out')
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(str(result.version), '2.14.10')

        # Removing an enhancement target is tolerated only by the legacy profile.
        (source / 'js' / 'app.js').write_text(
            APP_JS.replace('text:n("sda.status_messages.import_failed")\n', ''),
            encoding='utf-8')
        legacy = self.build(source=source, output=self.root / 'legacy-out-2')
        self.assertTrue(legacy.ok, legacy.errors)


if __name__ == '__main__':
    unittest.main()
