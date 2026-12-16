"""CRX support: parsing, id/version detection, downloading and history."""

from __future__ import annotations

from .detector import detect_extension_id, detect_version, extract_extension_id
from .downloader import DownloadedCrx, ExtensionDownloader
from .history import (
    KNOWN_VERSIONS,
    STATUS_DOWNLOADED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_PORTED,
    STATUS_UNAVAILABLE,
    HistoryCatalog,
    VersionRecord,
    utc_now,
)
from .parser import CrxArchive, CrxHeader, extension_id_from_key, parse_crx
from .sources import (
    ChromeWebStoreSource,
    Crx4ChromeSource,
    CrxRequest,
    CrxSource,
    FetchedCrx,
    HttpClient,
    HttpResponse,
    LocalFileSource,
    UrllibHttpClient,
    default_sources,
)

__all__ = [
    'ChromeWebStoreSource',
    'Crx4ChromeSource',
    'CrxArchive',
    'CrxHeader',
    'CrxRequest',
    'CrxSource',
    'DownloadedCrx',
    'ExtensionDownloader',
    'FetchedCrx',
    'HistoryCatalog',
    'HttpClient',
    'HttpResponse',
    'KNOWN_VERSIONS',
    'LocalFileSource',
    'STATUS_DOWNLOADED',
    'STATUS_FAILED',
    'STATUS_PENDING',
    'STATUS_PORTED',
    'STATUS_UNAVAILABLE',
    'UrllibHttpClient',
    'VersionRecord',
    'default_sources',
    'detect_extension_id',
    'detect_version',
    'extension_id_from_key',
    'extract_extension_id',
    'parse_crx',
    'utc_now',
]
