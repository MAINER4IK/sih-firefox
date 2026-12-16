import unittest

from support import ROOT  # noqa: F401  (puts the project root on sys.path)

from sih_firefox.errors import VersionError
from sih_firefox.version import ExtensionVersion


class ParseTests(unittest.TestCase):
    def test_parses_two_to_four_components(self):
        self.assertEqual(ExtensionVersion.parse('2.15.0').parts, (2, 15, 0))
        self.assertEqual(ExtensionVersion.parse('2.14.10.0').parts, (2, 14, 10, 0))
        self.assertEqual(ExtensionVersion.parse('v2.9.14').parts, (2, 9, 14))
        self.assertEqual(ExtensionVersion.parse(3).parts, (3,))

    def test_rejects_garbage(self):
        for value in ('', 'abc', '2.x.0', '2..1', '2.15.0.0.1', '2.15.0 - beta'):
            with self.subTest(value=value), self.assertRaises(VersionError):
                ExtensionVersion.parse(value)

    def test_round_trip(self):
        version = ExtensionVersion.parse('2.14.10.0')
        self.assertEqual(ExtensionVersion.parse(str(version)), version)


class CompareTests(unittest.TestCase):
    def test_numeric_not_lexicographic(self):
        self.assertGreater(ExtensionVersion.parse('2.9.10'), ExtensionVersion.parse('2.9.9'))
        self.assertGreater(ExtensionVersion.parse('2.15.0'), ExtensionVersion.parse('2.14.99'))

    def test_trailing_zero_is_equal(self):
        self.assertEqual(ExtensionVersion.parse('2.15'), ExtensionVersion.parse('2.15.0.0'))
        self.assertEqual(hash(ExtensionVersion.parse('2.15')),
                         hash(ExtensionVersion.parse('2.15.0')))

    def test_helpers(self):
        version = ExtensionVersion.parse('2.14.10')
        self.assertTrue(version.at_least('2.9.14'))
        self.assertFalse(version.at_least('2.15.0'))
        self.assertTrue(version.below('2.15.0'))
        self.assertTrue(version.between('2.9.0', '2.15.0'))
        self.assertEqual(version.major_minor, '2.14')

    def test_sorting(self):
        versions = ['2.11.10', '2.9.9', '2.15.0', '2.9.23', '2.14.10']
        ordered = sorted(versions, key=ExtensionVersion.parse)
        self.assertEqual(ordered, ['2.9.9', '2.9.23', '2.11.10', '2.14.10', '2.15.0'])


if __name__ == '__main__':
    unittest.main()
