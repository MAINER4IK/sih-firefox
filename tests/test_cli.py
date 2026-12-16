import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from support import APP_JS, ASSETS, ROOT, make_crx3, make_zip, synthetic_source

from sih_firefox.cli import main


def run(args):
    output = io.StringIO()
    with redirect_stdout(output):
        code = main(args)
    return code, output.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory()
        self.root = Path(self._temporary.name)
        self.source = synthetic_source(self.root / 'chrome-src')
        self.output = self.root / 'firefox-ext'

    def tearDown(self):
        self._temporary.cleanup()

    def test_legacy_flags_still_build(self):
        code, output = run(['--src', str(self.source), '--out', str(self.output),
                            '--assets', str(ASSETS), '--root', str(ROOT)])
        self.assertEqual(code, 0, output)
        self.assertIn('[done]', output)
        self.assertTrue((self.output / 'manifest.json').is_file())

    def test_build_subcommand(self):
        code, _ = run(['build', '--src', str(self.source), '--out', str(self.output),
                       '--assets', str(ASSETS), '--root', str(ROOT)])
        self.assertEqual(code, 0)

    def test_failed_build_exits_non_zero(self):
        (self.source / 'js' / 'app.js').write_text(
            APP_JS.replace('text:n("sda.status_messages.import_failed")\n', ''),
            encoding='utf-8')
        code, output = run(['--src', str(self.source), '--out', str(self.output),
                            '--assets', str(ASSETS), '--root', str(ROOT)])
        self.assertEqual(code, 1)
        self.assertIn('[failed]', output)

    def test_report_command(self):
        code, output = run(['report', '--src', str(self.source),
                            '--assets', str(ASSETS), '--root', str(ROOT)])
        self.assertEqual(code, 0, output)
        self.assertIn('compatibility: SIH 2.15.0', output)
        self.assertIn('profile: modern', output)

    def test_report_writes_json(self):
        target = self.root / 'report.json'
        code, _ = run(['report', '--src', str(self.source), '--assets', str(ASSETS),
                       '--json', str(target), '--root', str(ROOT)])
        self.assertEqual(code, 0)
        self.assertIn('"version": "2.15.0"', target.read_text(encoding='utf-8'))

    def test_fetch_ports_a_local_crx_file(self):
        files = {path.relative_to(self.source).as_posix(): path.read_bytes()
                 for path in self.source.rglob('*') if path.is_file()}
        crx = self.root / 'downloaded crx.crx'  # a mirror-style name, id unknown
        crx.write_bytes(make_crx3(make_zip(files)))
        code, output = run(['fetch', str(crx), '--root', str(self.root),
                            '--assets', str(ASSETS), '--keep-build'])
        self.assertEqual(code, 0, output)
        self.assertIn('[crx] extracted', output)
        catalog = json.loads((self.root / 'versions' / 'history.json')
                             .read_text(encoding='utf-8'))
        entry = next(item for item in catalog['versions']
                     if item['version'] == '2.15.0')
        self.assertEqual(entry['status'], 'ported')
        self.assertEqual(entry['source'], 'local-file')
        self.assertTrue((self.root / 'versions' / '2.15.0' / 'firefox-ext'
                         / 'manifest.json').is_file())

    def test_missing_source_exits_with_two(self):
        code, output = run(['--src', str(self.root / 'nope'), '--out', str(self.output),
                            '--assets', str(ASSETS), '--root', str(ROOT)])
        self.assertEqual(code, 2)
        self.assertIn('source directory does not exist', output)


if __name__ == '__main__':
    unittest.main()
