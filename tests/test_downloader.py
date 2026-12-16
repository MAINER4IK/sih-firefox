import tempfile
import unittest
import urllib.parse
from pathlib import Path

from support import crx_for, expected_id, make_crx2, make_crx3, manifest_zip

from sih_firefox.crx.downloader import ExtensionDownloader
from sih_firefox.crx.sources import (
    ChromeWebStoreSource,
    Crx4ChromeSource,
    CrxRequest,
    CrxSource,
    FetchedCrx,
    HttpResponse,
)
from sih_firefox.errors import DownloadError, VersionUnavailableError
from sih_firefox.log import silent_logger
from sih_firefox.version import ExtensionVersion

EXTENSION_ID = 'cmeakgjggjdlcpncigglobpjbkabhmjl'
KEY = b'downloader-test-key'
KEY_ID = expected_id(KEY)


class FakeHttp:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def get(self, url, *, timeout=120.0):
        self.calls.append(url)
        if url not in self.pages:
            raise DownloadError(f'HTTP 404 for {url}')
        return HttpResponse(self.pages[url], url, 200)


class StubSource(CrxSource):
    def __init__(self, name, data=None, error=None):
        self.name = name
        self.data = data
        self.error = error
        self.calls = 0

    def fetch(self, request, http):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return FetchedCrx(self.data, f'stub://{self.name}', self.name)


def good_crx(version='2.15.0', key=KEY):
    return crx_for(version, public_key=key)


class DownloaderTests(unittest.TestCase):
    def test_downloads_and_validates(self):
        source = StubSource('stub', good_crx())
        downloader = ExtensionDownloader([source], cache_dir=None, logger=silent_logger())
        downloaded = downloader.fetch(CrxRequest(KEY_ID, ExtensionVersion.parse('2.15.0')))
        self.assertEqual(str(downloaded.version), '2.15.0')
        self.assertEqual(downloaded.source, 'stub')
        self.assertEqual(downloaded.sha256, downloaded.archive.sha256)
        self.assertFalse(downloaded.cached)

    def test_falls_back_to_the_next_source(self):
        first = StubSource('first', error=DownloadError('down'))
        second = StubSource('second', good_crx())
        downloader = ExtensionDownloader([first, second], cache_dir=None)
        downloaded = downloader.fetch(CrxRequest(KEY_ID))
        self.assertEqual(downloaded.source, 'second')
        self.assertEqual(first.calls, 1)

    def test_version_mismatch_is_rejected(self):
        downloader = ExtensionDownloader(
            [StubSource('stub', good_crx('2.14.10'))], cache_dir=None)
        with self.assertRaises(VersionUnavailableError) as caught:
            downloader.fetch(CrxRequest(KEY_ID, ExtensionVersion.parse('2.15.0')))
        self.assertIn('served v2.14.10', str(caught.exception))

    def test_all_sources_without_the_version_are_unavailable(self):
        downloader = ExtensionDownloader([
            StubSource('one', good_crx('2.14.10')),
            StubSource('two', error=VersionUnavailableError('not listed')),
        ], cache_dir=None)
        with self.assertRaises(VersionUnavailableError):
            downloader.fetch(CrxRequest(KEY_ID, ExtensionVersion.parse('2.15.0')))

    def test_transport_failure_is_not_reported_as_unavailable(self):
        downloader = ExtensionDownloader([
            StubSource('one', error=DownloadError('connection reset')),
        ], cache_dir=None)
        with self.assertRaises(DownloadError) as caught:
            downloader.fetch(CrxRequest(KEY_ID, ExtensionVersion.parse('2.15.0')))
        self.assertNotIsInstance(caught.exception, VersionUnavailableError)

    def test_extension_id_mismatch_is_rejected(self):
        downloader = ExtensionDownloader(
            [StubSource('stub', good_crx())], cache_dir=None)
        with self.assertRaises(DownloadError) as caught:
            downloader.fetch(CrxRequest(EXTENSION_ID))
        self.assertIn('instead of', str(caught.exception))

    def test_sha256_mismatch_is_rejected(self):
        downloader = ExtensionDownloader(
            [StubSource('stub', good_crx())], cache_dir=None)
        with self.assertRaises(DownloadError) as caught:
            downloader.fetch(CrxRequest(KEY_ID), expected_sha256='0' * 64)
        self.assertIn('sha256 mismatch', str(caught.exception))

    def test_http_200_html_page_is_not_trusted(self):
        downloader = ExtensionDownloader(
            [StubSource('stub', b'<html>Just a moment...</html>')], cache_dir=None)
        with self.assertRaises(DownloadError) as caught:
            downloader.fetch(CrxRequest(KEY_ID))
        self.assertIn('CR24', str(caught.exception))

    def test_crx2_is_accepted(self):
        downloader = ExtensionDownloader(
            [StubSource('stub', make_crx2(manifest_zip(), KEY))], cache_dir=None)
        downloaded = downloader.fetch(CrxRequest(KEY_ID))
        self.assertEqual(downloaded.archive.header.version, 2)
        self.assertEqual(downloaded.archive.extension_id, KEY_ID)

    def test_cache_is_written_and_reused(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            source = StubSource('stub', good_crx())
            downloader = ExtensionDownloader([source], cache_dir=cache)
            request = CrxRequest(KEY_ID, ExtensionVersion.parse('2.15.0'))
            first = downloader.fetch(request)
            second = downloader.fetch(request)
            self.assertFalse(first.cached)
            self.assertTrue(second.cached)
            self.assertEqual(source.calls, 1)
            self.assertTrue((cache / f'{KEY_ID}-2.15.0.crx').is_file())

    def test_corrupt_cache_is_discarded(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            (cache / f'{KEY_ID}-2.15.0.crx').write_bytes(b'garbage')
            source = StubSource('stub', good_crx())
            downloader = ExtensionDownloader([source], cache_dir=cache)
            downloaded = downloader.fetch(
                CrxRequest(KEY_ID, ExtensionVersion.parse('2.15.0')))
            self.assertFalse(downloaded.cached)
            self.assertEqual(source.calls, 1)

    def test_force_ignores_the_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = StubSource('stub', good_crx())
            downloader = ExtensionDownloader([source], cache_dir=Path(temporary))
            request = CrxRequest(KEY_ID, ExtensionVersion.parse('2.15.0'))
            downloader.fetch(request)
            downloader.fetch(request, force=True)
            self.assertEqual(source.calls, 2)

    def test_all_sources_failing_reports_each_reason(self):
        downloader = ExtensionDownloader([
            StubSource('one', error=DownloadError('nope')),
            StubSource('two', b'not a crx'),
        ], cache_dir=None)
        with self.assertRaises(DownloadError) as caught:
            downloader.fetch(CrxRequest(KEY_ID))
        message = str(caught.exception)
        self.assertIn('one: nope', message)
        self.assertIn('two:', message)


class ChromeWebStoreSourceTests(unittest.TestCase):
    def test_url_requests_the_extension(self):
        http = FakeHttp({})
        source = ChromeWebStoreSource()
        url = None
        try:
            source.fetch(CrxRequest(EXTENSION_ID), http)
        except DownloadError:
            pass
        url = http.calls[0]
        self.assertIn('response=redirect', url)
        self.assertIn(f'x=id%3D{EXTENSION_ID}%26uc', url)
        self.assertIn('acceptformat=crx2%2Ccrx3', url)

    def test_url_never_requests_a_version(self):
        # ``v=`` makes the endpoint answer 204 with an empty body when the
        # requested version is the current one, which is exactly the case when
        # porting the release that was just published.  The version is verified
        # after the download instead.
        http = FakeHttp({})
        try:
            ChromeWebStoreSource().fetch(
                CrxRequest(EXTENSION_ID, ExtensionVersion.parse('2.15.2')), http)
        except DownloadError:
            pass
        self.assertNotIn('v=', http.calls[0])
        self.assertIn(f'x=id%3D{EXTENSION_ID}%26uc', http.calls[0])


class Crx4ChromeSourceTests(unittest.TestCase):
    def _pages(self):
        direct = ('https://clients2.googleusercontent.com/crx/blobs/abc/'
                  'CMEAKGJGGJDLCPNCIGGLOBPJBKABHMJL_2_14_10_0.crx')
        encoded = urllib.parse.quote(direct, safe='')
        extensions = '<a href="/history/16732/">Version history</a>'
        history = (
            '<a href="/crx/16732/">Steam Inventory Helper v2.14.10</a>'
            '<a href="/crx/99999/">Steam Inventory Helper v2.15.0</a>'
        )
        detail = (
            '<a href="/go.php?p=16732&amp;i=' + EXTENSION_ID
            + '&amp;s=token&amp;l=' + encoded + '">Download Crx</a>'
            '<a href="https://f6.crx4chrome.com/crx.php?i=' + EXTENSION_ID
            + '&amp;v=2.14.10">Mirror</a>'
        )
        return {
            f'https://www.crx4chrome.com/extensions/{EXTENSION_ID}/': extensions.encode(),
            'https://www.crx4chrome.com/history/16732/': history.encode(),
            'https://www.crx4chrome.com/crx/16732/': detail.encode(),
            direct: crx_for('2.14.10'),
        }

    def test_resolves_history_entry_and_decodes_the_direct_link(self):
        http = FakeHttp(self._pages())
        source = Crx4ChromeSource()
        fetched = source.fetch(
            CrxRequest(EXTENSION_ID, ExtensionVersion.parse('2.14.10')), http)
        self.assertEqual(fetched.source, 'crx4chrome')
        self.assertTrue(http.calls[-1].startswith(
            'https://clients2.googleusercontent.com/'))
        self.assertTrue(http.calls[-1].endswith('_2_14_10_0.crx'))

    def test_direct_blob_url_without_crx_suffix_is_preferred(self):
        blob = 'https://clients2.googleusercontent.com/crx/blobs/abc/def'
        encoded = urllib.parse.quote(blob, safe='')
        pages = {
            f'https://www.crx4chrome.com/extensions/{EXTENSION_ID}/':
                b'<a href="/history/16732/">Version history</a>',
            'https://www.crx4chrome.com/history/16732/':
                b'<a href="/crx/1/">Steam Inventory Helper v2.15.0</a>',
            'https://www.crx4chrome.com/crx/1/': (
                '<a href="/go.php?p=1&amp;i=' + EXTENSION_ID + '&amp;l=' + encoded
                + '">Download Crx</a>'
                '<a href="/go.php?p=1&amp;i=' + EXTENSION_ID
                + '&amp;l=https%3A%2F%2Ff6.crx4chrome.com%2Fcrx.php%3Fi%3Dx">Mirror</a>'
            ).encode(),
            blob: crx_for('2.15.0'),
        }
        http = FakeHttp(pages)
        fetched = Crx4ChromeSource().fetch(CrxRequest(EXTENSION_ID), http)
        self.assertEqual(http.calls[-1], blob)
        self.assertEqual(fetched.data, pages[blob])

    def test_version_specific_blob_wins_over_the_latest_blob(self):
        latest = 'https://clients2.googleusercontent.com/crx/blobs/latest/latest'
        exact = 'https://clients2.googleusercontent.com/crx/blobs/old/old'
        detail = (
            '<a href="/go.php?l=' + urllib.parse.quote(latest, safe='')
            + '">\u21e8  Download Crx from Web Store</a>'
            '<a href="/go.php?l=' + urllib.parse.quote(exact, safe='')
            + '">Download Crx From Web Store Server</a>'
            '<a href="https://f6.crx4chrome.com/crx.php?i=' + EXTENSION_ID
            + '&amp;v=2.9.14">Download Crx From Crx4Chrome</a>'
        )
        pages = {
            f'https://www.crx4chrome.com/extensions/{EXTENSION_ID}/':
                b'<a href="/history/16732/">Version history</a>',
            'https://www.crx4chrome.com/history/16732/':
                b'<a href="/crx/439592/">Steam Inventory Helper v2.9.14</a>',
            'https://www.crx4chrome.com/crx/439592/': detail.encode(),
            latest: crx_for('2.15.0'),
            exact: crx_for('2.9.14'),
        }
        http = FakeHttp(pages)
        fetched = Crx4ChromeSource().fetch(
            CrxRequest(EXTENSION_ID, ExtensionVersion.parse('2.9.14')), http)
        self.assertEqual(http.calls[-1], exact)
        self.assertEqual(fetched.data, pages[exact])

    def test_latest_blob_is_used_when_no_version_is_requested(self):
        latest = 'https://clients2.googleusercontent.com/crx/blobs/latest/latest'
        exact = 'https://clients2.googleusercontent.com/crx/blobs/old/old'
        detail = (
            '<a href="/go.php?l=' + urllib.parse.quote(latest, safe='')
            + '">\u21e8  Download Crx from Web Store</a>'
            '<a href="/go.php?l=' + urllib.parse.quote(exact, safe='')
            + '">Download Crx From Web Store Server</a>'
        )
        pages = {
            f'https://www.crx4chrome.com/extensions/{EXTENSION_ID}/':
                b'<a href="/history/16732/">Version history</a>',
            'https://www.crx4chrome.com/history/16732/':
                b'<a href="/crx/16732/">Steam Inventory Helper v2.15.0</a>',
            'https://www.crx4chrome.com/crx/16732/': detail.encode(),
            latest: crx_for('2.15.0'),
            exact: crx_for('2.14.10'),
        }
        http = FakeHttp(pages)
        Crx4ChromeSource().fetch(CrxRequest(EXTENSION_ID), http)
        self.assertEqual(http.calls[-1], latest)

    def test_latest_version_when_none_is_requested(self):
        http = FakeHttp(self._pages())
        source = Crx4ChromeSource()
        # v2.15.0 is listed but its detail page is not served; the source must
        # pick the newest entry and fail on the missing page, not fall back.
        with self.assertRaises(DownloadError):
            source.fetch(CrxRequest(EXTENSION_ID), http)
        self.assertIn('/crx/99999/', http.calls[-1])

    def test_missing_version_is_reported(self):
        http = FakeHttp(self._pages())
        with self.assertRaises(VersionUnavailableError) as caught:
            Crx4ChromeSource().fetch(
                CrxRequest(EXTENSION_ID, ExtensionVersion.parse('2.9.14')), http)
        self.assertIn('2.9.14', str(caught.exception))

    def test_missing_history_is_reported(self):
        http = FakeHttp({f'https://www.crx4chrome.com/extensions/{EXTENSION_ID}/':
                         b'<html>nothing</html>'})
        with self.assertRaises(DownloadError):
            Crx4ChromeSource().fetch(CrxRequest(EXTENSION_ID), http)


if __name__ == '__main__':
    unittest.main()
