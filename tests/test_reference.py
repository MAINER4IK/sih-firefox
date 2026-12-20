"""Regression against the pinned upstream reference build.

The reference is a SHA-256 snapshot, not the generated ``firefox-ext/``
directory (which is ignored by Git): a fresh build of the pinned ``chrome-src``
must reproduce every one of its files byte for byte.  Set
``SIH_SKIP_SLOW_TESTS=1`` to skip the two full-tree checks while iterating.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from support import ASSETS, CHROME_SRC, ROOT, hash_tree, make_paths

from sih_firefox.builder import PortBuilder
from sih_firefox.log import silent_logger

FIXTURES = ROOT / 'tests' / 'fixtures'
SKIP_SLOW = os.environ.get('SIH_SKIP_SLOW_TESTS') == '1'


def read_snapshot(name: str) -> dict[str, str]:
    path = FIXTURES / name
    result: dict[str, str] = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        digest, relative = line.split('  ', 1)
        result[relative] = digest
    return result


def describe(actual: dict[str, str], expected: dict[str, str]) -> str:
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    changed = sorted(name for name in set(actual) & set(expected)
                     if actual[name] != expected[name])
    parts = []
    if missing:
        parts.append(f'{len(missing)} missing, first: {missing[:5]}')
    if extra:
        parts.append(f'{len(extra)} unexpected, first: {extra[:5]}')
    if changed:
        parts.append(f'{len(changed)} changed, first: {changed[:5]}')
    return '; '.join(parts) or 'no differences'


@unittest.skipIf(SKIP_SLOW, 'SIH_SKIP_SLOW_TESTS=1')
class ReferenceBuildTests(unittest.TestCase):
    def test_chrome_source_has_not_changed(self):
        expected = read_snapshot('chrome-src.sha256')
        actual = hash_tree(CHROME_SRC)
        self.assertEqual(actual, expected, describe(actual, expected))

    def test_build_reproduces_the_reference(self):
        expected = read_snapshot('firefox-ext.sha256')
        manifest = json.loads((CHROME_SRC / 'manifest.json').read_text(encoding='utf-8'))
        expected_version = str(manifest['version'])
        with tempfile.TemporaryDirectory(prefix='sih-reference-') as temporary:
            output = Path(temporary) / 'firefox-ext'
            paths = make_paths(ROOT, CHROME_SRC, output)
            result = PortBuilder(logger=silent_logger()).build(paths)
            self.assertTrue(result.ok, result.errors)
            self.assertEqual(str(result.version), expected_version)
            actual = hash_tree(output)
        self.assertEqual(actual, expected, describe(actual, expected))


if __name__ == '__main__':
    unittest.main()
