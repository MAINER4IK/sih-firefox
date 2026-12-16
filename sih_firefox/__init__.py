"""SIH-Firefox: builds a Firefox MV3 port of Steam Inventory Helper.

The public surface is intentionally small; ``port.py`` and
``python -m sih_firefox`` are thin clients of :func:`sih_firefox.cli.main`.
"""

from __future__ import annotations

from .build_result import BuildResult
from .builder import PortBuilder
from .constants import GECKO_ADDON_ID, GECKO_MIN_VERSION
from .errors import (
    BuildError,
    CrxError,
    DownloadError,
    PackageError,
    PatchError,
    PatchTargetError,
    SihFirefoxError,
    VersionError,
    VersionUnavailableError,
)
from .version import ExtensionVersion

__version__ = '0.1.0'

__all__ = [
    'BuildError',
    'BuildResult',
    'CrxError',
    'DownloadError',
    'ExtensionVersion',
    'GECKO_ADDON_ID',
    'GECKO_MIN_VERSION',
    'PackageError',
    'PatchError',
    'PatchTargetError',
    'PortBuilder',
    'SihFirefoxError',
    'VersionError',
    'VersionUnavailableError',
    '__version__',
]
