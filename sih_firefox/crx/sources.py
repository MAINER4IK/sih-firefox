"""CRX sources: the Chrome Web Store, CRX4Chrome and a local file.

Every source implements the same tiny contract, so the downloader can try them
in order and validate whatever comes back the same way.  A source never decides
that a download succeeded: only a validated CRX archive does.
"""

from __future__ import annotations

import html
import re
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence

from ..errors import DownloadError, VersionUnavailableError
from ..version import ExtensionVersion

USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) sih-firefox-port'


@dataclass(frozen=True)
class HttpResponse:
    data: bytes
    url: str
    status: int


class HttpClient(Protocol):
    def get(self, url: str, *, timeout: float) -> HttpResponse: ...


class UrllibHttpClient:
    """Minimal stdlib HTTP client with a hard response-size limit."""

    def __init__(
        self,
        user_agent: str = USER_AGENT,
        max_bytes: int = 512 * 1024 * 1024,
    ) -> None:
        self.user_agent = user_agent
        self.max_bytes = max_bytes

    def get(self, url: str, *, timeout: float = 120.0) -> HttpResponse:
        request = urllib.request.Request(url, headers={
            'User-Agent': self.user_agent,
            'Accept': '*/*',
        })
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                declared = response.headers.get('Content-Length')
                if declared and declared.isdigit() and int(declared) > self.max_bytes:
                    raise DownloadError(
                        f'response is too large: {declared} bytes from {url}')
                chunks: list[bytes] = []
                total = 0
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > self.max_bytes:
                        raise DownloadError(f'response exceeded {self.max_bytes} bytes: {url}')
                    chunks.append(chunk)
                return HttpResponse(b''.join(chunks), response.geturl(), response.status)
        except urllib.error.HTTPError as error:
            raise DownloadError(f'HTTP {error.code} for {url}') from error
        except urllib.error.URLError as error:
            raise DownloadError(f'cannot reach {url}: {error.reason}') from error


@dataclass(frozen=True)
class CrxRequest:
    extension_id: str
    version: ExtensionVersion | None = None

    def describe(self) -> str:
        return f'{self.extension_id}' + (f' v{self.version}' if self.version else ' (latest)')


@dataclass(frozen=True)
class FetchedCrx:
    data: bytes
    url: str
    source: str


class CrxSource(ABC):
    """One place a CRX can be downloaded from."""

    name: str

    @abstractmethod
    def fetch(self, request: CrxRequest, http: HttpClient) -> FetchedCrx:
        raise NotImplementedError


class ChromeWebStoreSource(CrxSource):
    """Official ``update2`` endpoint.  Only ever serves the current version."""

    name = 'chrome-web-store'
    endpoint = 'https://clients2.google.com/service/update2/crx'

    def __init__(self, product_version: str = '140.0') -> None:
        self.product_version = product_version

    def fetch(self, request: CrxRequest, http: HttpClient) -> FetchedCrx:
        # ``v=`` must not be sent: the endpoint answers 204 with an empty body
        # when the requested version equals the current one, which is exactly
        # the "port the release we just shipped" case.  Without ``v`` it always
        # serves the current CRX and the downloader verifies the version.
        query = urllib.parse.urlencode({
            'response': 'redirect',
            'prodversion': self.product_version,
            'acceptformat': 'crx2,crx3',
            'x': f'id={request.extension_id}&uc',
        })
        response = http.get(f'{self.endpoint}?{query}')
        return FetchedCrx(response.data, response.url, self.name)


class Crx4ChromeSource(CrxSource):
    """Resolves an extension id to a mirror detail page, then to the CRX URL.

    The detail page links ``/go.php?...&l=<urlencoded direct CRX URL>``; the
    direct ``clients2.googleusercontent.com`` address is preferred because the
    ``go.php`` redirect itself is relative and was the reason an earlier probe
    downloaded an HTML page.
    """

    name = 'crx4chrome'
    base = 'https://www.crx4chrome.com'
    _HISTORY_LINK = re.compile(r'href="(/history/\d+/)"')
    _DETAIL_LINK = re.compile(r'<a[^>]+href="(/crx/\d+/)"[^>]*>(.*?)</a>', re.DOTALL)
    _TAG = re.compile(r'<[^>]+>')
    _ANCHOR = re.compile(r'<a\b([^>]*)>(.*?)</a>', re.DOTALL | re.IGNORECASE)
    _HREF = re.compile(r'href\s*=\s*"([^"]*)"', re.IGNORECASE)

    def __init__(self) -> None:
        self._history_cache: dict[str, str] = {}

    def fetch(self, request: CrxRequest, http: HttpClient) -> FetchedCrx:
        history = self._history_for(request.extension_id, http)
        detail = self._detail_for(history, request.version, http)
        target = self._download_url(detail, request.version, http)
        response = http.get(target, timeout=600)
        return FetchedCrx(response.data, response.url, self.name)

    def _history_for(self, extension_id: str, http: HttpClient) -> str:
        if extension_id in self._history_cache:
            return self._history_cache[extension_id]
        page = http.get(f'{self.base}/extensions/{extension_id}/')
        text = page.data.decode('utf-8', 'replace')
        match = self._HISTORY_LINK.search(text)
        if not match:
            raise DownloadError(f'{self.name}: no version history for {extension_id}')
        url = self.base + match.group(1)
        self._history_cache[extension_id] = url
        return url

    def _detail_for(
        self,
        history_url: str,
        version: ExtensionVersion | None,
        http: HttpClient,
    ) -> str:
        page = http.get(history_url)
        text = page.data.decode('utf-8', 'replace')
        entries: list[tuple[ExtensionVersion, str]] = []
        for href, label in self._DETAIL_LINK.findall(text):
            label = html.unescape(self._TAG.sub(' ', label)).strip()
            found = re.search(r'v(\d+(?:\.\d+){1,3})\b', label)
            if not found:
                continue
            entries.append((ExtensionVersion.parse(found.group(1)), self.base + href))
        if not entries:
            raise DownloadError(f'{self.name}: no downloads listed at {history_url}')
        if version is None:
            return max(entries, key=lambda item: item[0])[1]
        for found, url in entries:
            if found == version:
                return url
        known = ', '.join(str(found) for found, _ in entries)
        raise VersionUnavailableError(
            f'{self.name}: version {version} is not listed (available: {known})')

    def _download_url(
        self,
        detail_url: str,
        version: ExtensionVersion | None,
        http: HttpClient,
    ) -> str:
        """Return the CRX URL for one detail page.

        A detail page always lists two Web Store blobs: the first is the current
        release, the second ("Download Crx From Web Store Server") is the file
        for the page's version.  Picking the first blob was the bug that made
        every historical fetch return the latest build, so the version-specific
        anchor wins when an exact version is requested.
        """
        page = http.get(detail_url).data.decode('utf-8', 'replace')
        latest: list[str] = []
        exact: list[str] = []
        direct: list[str] = []
        mirror: list[str] = []
        for label, href in self._anchors(page):
            target = self._resolve(href)
            if not target:
                continue
            parsed = urllib.parse.urlsplit(target)
            if parsed.hostname == 'clients2.googleusercontent.com':
                # Blob URLs have no .crx suffix; they are direct files.
                if 'server' in label.lower():
                    exact.append(target)
                else:
                    latest.append(target)
            elif target.endswith('.crx') or '.crx?' in target:
                direct.append(target)
            elif 'crx.php' in target:
                # f6.crx4chrome.com/crx.php?... is a mirror, not the file.
                mirror.append(target)
        if version is not None:
            if exact:
                return exact[0]
            if latest:
                return latest[-1]
        for bucket in (latest, exact, direct, mirror):
            if bucket:
                return bucket[0]
        raise DownloadError(f'{self.name}: no CRX download link at {detail_url}')

    def _anchors(self, page: str) -> list[tuple[str, str]]:
        anchors: list[tuple[str, str]] = []
        for match in self._ANCHOR.finditer(page):
            href = self._HREF.search(match.group(1))
            if not href:
                continue
            label = html.unescape(self._TAG.sub(' ', match.group(2))).strip()
            anchors.append((label, html.unescape(href.group(1))))
        return anchors

    @staticmethod
    def _resolve(href: str) -> str:
        """Unwrap ``/go.php?...&l=<target>`` into the target URL."""
        parsed = urllib.parse.urlsplit(href)
        if parsed.path.endswith('go.php'):
            return (urllib.parse.parse_qs(parsed.query).get('l') or [''])[0]
        return href


class LocalFileSource(CrxSource):
    """An already downloaded CRX or ZIP file."""

    name = 'local-file'

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def fetch(self, request: CrxRequest, http: HttpClient) -> FetchedCrx:
        try:
            data = self.path.read_bytes()
        except OSError as error:
            raise DownloadError(f'cannot read {self.path}: {error}') from error
        return FetchedCrx(data, str(self.path), self.name)


def default_sources(local: str | Path | None = None) -> Sequence[CrxSource]:
    sources: list[CrxSource] = [ChromeWebStoreSource()]
    if local is not None:
        sources.insert(0, LocalFileSource(local))
    sources.append(Crx4ChromeSource())
    return sources
