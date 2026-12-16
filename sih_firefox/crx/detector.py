"""Extension id and package version detection.

Users paste either a Web Store link, a raw id, a ``chrome-extension://`` URL or
a link from a CRX mirror.  All of those have to resolve to the same 32-character
Chrome extension id.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..errors import VersionError
from ..manifest import load_manifest
from ..version import ExtensionVersion

_ID = r'[a-p]{32}'
_EXTENSION_URL = re.compile(rf'chrome-extension://({_ID})', re.IGNORECASE)
_WEBSTORE_PATH = re.compile(rf'webstore/detail/(?:[^/?#]+/)?({_ID})', re.IGNORECASE)
_QUERY_ID = re.compile(rf'[?&](?:id|x)=([^&]*?{_ID})', re.IGNORECASE)
_BARE_ID = re.compile(rf'(?<![0-9a-z])({_ID})(?![0-9a-z])', re.IGNORECASE)


def extract_extension_id(value: str) -> str | None:
    """Return the Chrome extension id contained in ``value``, if any."""
    if not value:
        return None
    text = value.strip()
    for pattern in (_EXTENSION_URL, _WEBSTORE_PATH, _QUERY_ID):
        match = pattern.search(text)
        if match:
            return match.group(1).lower()
    match = _BARE_ID.search(text)
    return match.group(1).lower() if match else None


def detect_version(directory: str | Path) -> ExtensionVersion:
    """Read the extension version from ``<directory>/manifest.json``."""
    manifest = load_manifest(Path(directory) / 'manifest.json')
    version = manifest.get('version')
    if not version:
        raise VersionError(f'manifest has no version: {directory}')
    return ExtensionVersion.parse(version)


def detect_extension_id(value: str) -> str:
    extension_id = extract_extension_id(value)
    if extension_id is None:
        raise VersionError(
            f'cannot find a Chrome extension id in {value!r} '
            '(expected a Web Store link, a 32-character id or a chrome-extension:// URL)')
    return extension_id
