"""Downloading and validating CRX packages.

The downloader is the only component that trusts the network, and it trusts
nothing: every byte is checked for the CRX magic, the ZIP structure and CRCs,
the manifest, the version and the extension id before it is cached or returned.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from ..errors import CrxError, DownloadError, SihFirefoxError, VersionUnavailableError
from ..log import BuildLogger, silent_logger
from ..version import ExtensionVersion
from .parser import CrxArchive
from .sources import (
    CrxRequest,
    CrxSource,
    HttpClient,
    UrllibHttpClient,
    default_sources,
)

DEFAULT_CACHE_DIR = 'downloads'


@dataclass(frozen=True)
class DownloadedCrx:
    archive: CrxArchive
    source: str
    url: str
    cached: bool

    @property
    def version(self) -> ExtensionVersion:
        return self.archive.version

    @property
    def sha256(self) -> str:
        return self.archive.sha256

    @property
    def size(self) -> int:
        return self.archive.size


class ExtensionDownloader:
    def __init__(
        self,
        sources: Sequence[CrxSource] | None = None,
        http: HttpClient | None = None,
        cache_dir: str | Path | None = DEFAULT_CACHE_DIR,
        logger: BuildLogger | None = None,
        timeout: float = 600.0,
    ) -> None:
        self.sources: Sequence[CrxSource] = list(sources) if sources else default_sources()
        self.http = http or UrllibHttpClient()
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.logger = logger or silent_logger()
        self.timeout = timeout

    def fetch(
        self,
        request: CrxRequest,
        *,
        expected_sha256: str | None = None,
        force: bool = False,
    ) -> DownloadedCrx:
        cached = self._read_cache(request, expected_sha256, force)
        if cached is not None:
            return cached

        problems: list[str] = []
        attempted = 0
        unavailable = 0
        for source in self.sources:
            attempted += 1
            self.logger.debug(f'[crx] trying {source.name} for {request.describe()}')
            try:
                fetched = source.fetch(request, self.http)
            except VersionUnavailableError as error:
                unavailable += 1
                problems.append(f'{source.name}: {error}')
                self.logger.warn(f'[crx] {source.name}: {error}')
                continue
            except SihFirefoxError as error:
                problems.append(f'{source.name}: {error}')
                self.logger.warn(f'[crx] {source.name}: {error}')
                continue
            try:
                archive = CrxArchive(fetched.data, origin=fetched.url)
                archive.verify()
                self._validate(archive, request, expected_sha256)
            except VersionUnavailableError as error:
                unavailable += 1
                problems.append(f'{source.name}: {error}')
                self.logger.warn(f'[crx] {source.name} returned an unusable archive: {error}')
                continue
            except (CrxError, DownloadError) as error:
                problems.append(f'{source.name}: {error}')
                self.logger.warn(f'[crx] {source.name} returned an unusable archive: {error}')
                continue
            self.logger.info(
                '[crx] {} downloaded v{} from {}: {} bytes, sha256 {}'.format(
                    request.extension_id, archive.version, source.name,
                    archive.size, archive.sha256))
            self._write_cache(archive)
            return DownloadedCrx(archive, source.name, fetched.url, cached=False)

        message = 'cannot download {}: {}'.format(
            request.describe(),
            '; '.join(problems) if problems else 'no source is configured',
        )
        if request.version is not None and attempted and unavailable == attempted:
            raise VersionUnavailableError(message)
        raise DownloadError(message)

    # -- validation ---------------------------------------------------------

    @staticmethod
    def _validate(
        archive: CrxArchive,
        request: CrxRequest,
        expected_sha256: str | None,
    ) -> None:
        if request.version is not None:
            version = archive.version
            if version != request.version:
                raise VersionUnavailableError(
                    f'source served v{version} instead of the requested v{request.version}')
        if archive.extension_id and archive.extension_id != request.extension_id:
            raise DownloadError(
                f'source served extension {archive.extension_id} '
                f'instead of {request.extension_id}')
        if expected_sha256 and archive.sha256 != expected_sha256.lower():
            raise DownloadError(
                f'sha256 mismatch: expected {expected_sha256}, got {archive.sha256}')

    # -- cache --------------------------------------------------------------

    def _cache_file(self, request: CrxRequest) -> Path | None:
        if self.cache_dir is None or request.version is None:
            return None
        return self.cache_dir / f'{request.extension_id}-{request.version}.crx'

    def _read_cache(
        self,
        request: CrxRequest,
        expected_sha256: str | None,
        force: bool,
    ) -> DownloadedCrx | None:
        path = self._cache_file(request)
        if force or path is None or not path.is_file():
            return None
        try:
            archive = CrxArchive.from_path(path)
            archive.verify()
            self._validate(archive, request, expected_sha256)
        except SihFirefoxError as error:
            self.logger.warn(f'[crx] discarding cached {path.name}: {error}')
            path.unlink(missing_ok=True)
            return None
        self.logger.debug(f'[crx] using cached {path.name}')
        return DownloadedCrx(archive, 'cache', str(path), cached=True)

    def _write_cache(self, archive: CrxArchive) -> None:
        if self.cache_dir is None:
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        extension_id = archive.extension_id or 'unknown'
        path = self.cache_dir / f'{extension_id}-{archive.version}.crx'
        partial = path.with_suffix(path.suffix + '.part')
        partial.write_bytes(archive.raw)  # validated bytes, written atomically
        os.replace(partial, path)
        self.logger.debug(f'[crx] cached {path.name}')
