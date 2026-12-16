import io
import unittest
import zipfile

from support import (
    expected_id,
    make_crx2,
    make_crx3,
    make_zip,
    manifest_zip,
    sha256_bytes,
)

from sih_firefox.crx.detector import (
    detect_extension_id,
    detect_version,
    extract_extension_id,
)
from sih_firefox.crx.parser import CrxArchive, extension_id_from_key, parse_crx
from sih_firefox.errors import CrxError, VersionError


class HeaderTests(unittest.TestCase):
    def test_crx2_header(self):
        key = b'crx2-key-material'
        header = parse_crx(make_crx2(manifest_zip(), key, b'sig'))
        self.assertEqual(header.version, 2)
        self.assertEqual(header.public_key, key)
        self.assertEqual(header.signatures, (b'sig',))
        self.assertEqual(header.crx_id, extension_id_from_key(key))

    def test_crx3_header(self):
        key = b'crx3-key-material'
        header = parse_crx(make_crx3(manifest_zip(), key, b'sig'))
        self.assertEqual(header.version, 3)
        self.assertEqual(header.public_key, key)
        self.assertEqual(header.signatures, (b'sig',))
        self.assertEqual(header.crx_id, expected_id(key))

    def test_rejects_non_crx(self):
        with self.assertRaises(CrxError):
            parse_crx(b'PK\x03\x04' + b'0' * 100)

    def test_rejects_unknown_version(self):
        data = b'Cr24' + (9).to_bytes(4, 'little') + b'0' * 100
        with self.assertRaises(CrxError):
            parse_crx(data)

    def test_rejects_truncated_header(self):
        data = b'Cr24' + (2).to_bytes(4, 'little') + (1000).to_bytes(4, 'little') \
            + (1000).to_bytes(4, 'little')
        with self.assertRaises(CrxError):
            parse_crx(data)

    def test_rejects_payload_that_is_not_a_zip(self):
        data = b'Cr24' + (3).to_bytes(4, 'little') + (0).to_bytes(4, 'little') + b'not a zip!'
        with self.assertRaises(CrxError):
            parse_crx(data)

    def test_rejects_empty_and_tiny_files(self):
        for data in (b'', b'Cr', b'Cr24'):
            with self.subTest(data=data), self.assertRaises(CrxError):
                parse_crx(data)


class ArchiveTests(unittest.TestCase):
    def test_version_sha_and_size(self):
        data = make_crx3(manifest_zip('2.14.10'))
        archive = CrxArchive(data)
        archive.verify()
        self.assertEqual(str(archive.version), '2.14.10')
        self.assertEqual(archive.sha256, sha256_bytes(data))
        self.assertEqual(archive.size, len(data))

    def test_crx2_archive(self):
        archive = CrxArchive(make_crx2(manifest_zip('2.10.0')))
        archive.verify()
        self.assertEqual(str(archive.version), '2.10.0')

    def test_missing_manifest_is_rejected(self):
        archive = CrxArchive(make_crx3(make_zip({'other.json': '{}'})))
        with self.assertRaises(CrxError):
            archive.verify()

    def test_invalid_manifest_json_is_rejected(self):
        archive = CrxArchive(make_crx3(make_zip({'manifest.json': '{oops'})))
        with self.assertRaises(CrxError):
            archive.manifest()

    def test_manifest_without_version_is_rejected(self):
        payload = make_zip({'manifest.json': '{"name":"x"}'})
        with self.assertRaises(CrxError):
            _ = CrxArchive(make_crx3(payload)).version

    def test_corrupt_zip_crc_is_rejected(self):
        payload = bytearray(manifest_zip())
        # Flip a byte inside the compressed data; the central directory still
        # parses, so only the CRC check can catch this.
        for index in range(40, len(payload) - 40):
            if payload[index] not in (0x50, 0x4B):
                payload[index] ^= 0xFF
                break
        else:  # pragma: no cover - defensive
            self.skipTest('could not find a byte to corrupt')
        archive = CrxArchive(make_crx3(bytes(payload)))
        with self.assertRaises((CrxError, zipfile.BadZipFile)):
            archive.verify()

    def test_truncated_zip_is_rejected(self):
        payload = manifest_zip()[:-10]
        archive = CrxArchive(make_crx3(payload))
        with self.assertRaises(CrxError):
            archive.verify()


class ExtractTests(unittest.TestCase):
    def test_extracts_tree(self):
        import tempfile
        from pathlib import Path
        payload = make_zip({
            'manifest.json': '{"version":"2.15.0"}',
            'js/a.js': 'var a=1;',
            'assets/logo.svg': '<svg/>',
        })
        archive = CrxArchive(make_crx3(payload))
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / 'extracted'
            count = archive.extract(target)
            self.assertEqual(count, 3)
            self.assertEqual((target / 'js' / 'a.js').read_text(encoding='utf-8'),
                             'var a=1;')
            self.assertTrue((target / 'assets' / 'logo.svg').is_file())

    def test_rejects_parent_traversal(self):
        payload = make_zip({
            'manifest.json': '{"version":"2.15.0"}',
            '..\\evil.js': 'bad',
        })
        archive = CrxArchive(make_crx3(payload))
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(CrxError):
                archive.extract(Path(temporary) / 'out')

    def test_rejects_absolute_paths(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('manifest.json', '{"version":"2.15.0"}')
            archive.writestr('/etc/passwd', 'bad')
        archive = CrxArchive(make_crx3(buffer.getvalue()))
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(CrxError):
                archive.extract(Path(temporary) / 'out')

    def test_rejects_symlinks(self):
        import stat
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('manifest.json', '{"version":"2.15.0"}')
            info = zipfile.ZipInfo('link')
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, 'target')
        archive = CrxArchive(make_crx3(buffer.getvalue()))
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(CrxError):
                archive.extract(Path(temporary) / 'out')


class DetectorTests(unittest.TestCase):
    def test_extracts_ids_from_common_links(self):
        extension_id = 'cmeakgjggjdlcpncigglobpjbkabhmjl'
        values = [
            extension_id,
            f'chrome-extension://{extension_id}/popup.html',
            f'https://chromewebstore.google.com/detail/steam-inventory-helper/{extension_id}',
            f'https://chrome.google.com/webstore/detail/x/{extension_id}?hl=en',
            f'https://example.invalid/?id={extension_id}',
            f'  {extension_id.upper()}  ',
        ]
        for value in values:
            with self.subTest(value=value):
                self.assertEqual(extract_extension_id(value), extension_id)

    def test_returns_none_for_unknown_text(self):
        for value in ('', 'hello', 'https://example.com/crx/16732/'):
            self.assertIsNone(extract_extension_id(value), value)

    def test_detect_extension_id_raises_for_garbage(self):
        with self.assertRaises(VersionError):
            detect_extension_id('not a link')

    def test_detect_version(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'manifest.json').write_text('{"version":"2.9.14"}', encoding='utf-8')
            self.assertEqual(str(detect_version(root)), '2.9.14')


if __name__ == '__main__':
    unittest.main()
