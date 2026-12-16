"""Firefox manifest generation and match-pattern normalisation."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .constants import (
    BACKGROUND_SHIMS,
    CHROME_EXTENSION_ID,
    FIREFOX_DIR,
    GECKO_ADDON_ID,
    GECKO_MIN_VERSION,
)
from .errors import PackageError


def split_match(pattern: str) -> tuple[str, str, str] | None:
    """Split a match pattern into (scheme, host, path) for de-duplication."""
    value = pattern.strip()
    if '://' not in value:
        return None
    scheme, rest = value.split('://', 1)
    slash = rest.find('/')
    if slash < 0:
        return scheme, rest, '/*'
    return scheme, rest[:slash], rest[slash:]


def normalize_matches(matches: Iterable[str]) -> list[str]:
    """Drop exact duplicates and https/http variants already covered by ``*://``.

    The Chrome manifest lists the same origin twice (content scripts use
    ``*://``, externally_connectable uses ``https://``).  In Firefox both lists
    become one and the duplicates only slow down matching.
    """
    parsed: list[tuple[str, tuple[str, str, str]]] = []
    seen: set[tuple[str, str, str]] = set()
    for pattern in matches:
        parts = split_match(pattern)
        if not parts or parts in seen:
            continue
        seen.add(parts)
        parsed.append((pattern, parts))
    wildcard = {(host, path) for scheme, host, path in seen if scheme == '*'}
    result: list[str] = []
    for pattern, (scheme, host, path) in parsed:
        if scheme in ('http', 'https') and (host, path) in wildcard:
            continue
        result.append(pattern)
    return result


def collect_bridge_matches(manifest: Mapping[str, Any]) -> list[str]:
    """Origins the old build injected into plus those allowed to message it."""
    matches: list[str] = []
    for entry in manifest.get('content_scripts', []):
        matches.extend(entry.get('matches', []))
    external = manifest.get('externally_connectable') or {}
    matches.extend(external.get('matches', []))
    # Fallback for pages that are not in the Chrome manifest but load SIH UI.
    matches.extend([
        'https://*.steaminventoryhelper.com/*',
        'https://*.sih.app/*',
        'https://*.sihrep.com/*',
    ])
    return normalize_matches(matches)


# Resources the package exposes to the bridge origins.  Kept next to the
# manifest builder because the list is part of the Firefox contract.
_WEB_ACCESSIBLE_RESOURCES: tuple[str, ...] = (
    '_locales/*',
    'font/*',
    'css/*',
    'css/fonts/*',
    'assets/*',
    'bundle/js/*.js',
    'bundle/css/*',
    'js/*.js',
    'js/*.js.map',
    'js/*.css',
    'js/*.png',
    'js/*.svg',
    'js/*/*.js',
    'js/*/*.css',
    'js/*/*.png',
    'js/*/*.svg',
    'js/*/*/*.js',
    'js/*/*/*.css',
    'js/*/*/*.png',
    'js/*/*/*.svg',
    'js/angular/assets/*',
    f'{FIREFOX_DIR}/*.js',
)

# Permissions that must not appear in the Firefox manifest.
_REMOVED_PERMISSIONS = frozenset({
    'background',
    'declarativeNetRequest',
    'declarativeNetRequestFeedback',
})


@dataclass
class ManifestBuilder:
    """Builds the Firefox manifest from the Chrome manifest.

    The builder is a value object: it holds policy (add-on id, minimum version,
    data collection categories), not build state.
    """

    gecko_id: str = GECKO_ADDON_ID
    min_version: str = GECKO_MIN_VERSION
    firefox_dir: str = FIREFOX_DIR
    homepage_url: str = 'https://steaminventoryhelper.com/'
    data_collection_required: Sequence[str] = field(default_factory=lambda: (
        'personallyIdentifyingInfo',
        'browsingActivity',
        'websiteContent',
    ))
    data_collection_optional: Sequence[str] = field(default_factory=lambda: (
        'authenticationInfo',
        'technicalAndInteraction',
    ))

    def build(
        self,
        source: Mapping[str, Any],
        background_scripts: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        manifest_version = source.get('manifest_version')
        if manifest_version == 2:
            return self._build_mv2(source, background_scripts)
        if manifest_version != 3:
            raise PackageError(
                'the Chrome manifest is not Manifest V3: '
                f"manifest_version={manifest_version!r}")

        manifest: dict[str, Any] = {}
        manifest['manifest_version'] = 3
        manifest['name'] = source.get('name', 'Steam Inventory Helper')
        manifest['short_name'] = source.get('short_name', 'SIH')
        manifest['description'] = source.get('description', 'Steam Inventory Helper')
        manifest['default_locale'] = source.get('default_locale', 'en')
        manifest['version'] = source.get('version', '0')
        manifest['homepage_url'] = self.homepage_url
        manifest['incognito'] = 'spanning'
        manifest['icons'] = source.get('icons', {'128': 'assets/icon128.png'})
        manifest['action'] = source.get('action', {})
        if 'options_ui' in source:
            manifest['options_ui'] = source['options_ui']

        # background-marker.js must come first: compat.js installs the blocking
        # webRequest based DNR polyfill only when it sees the marker.
        scripts = list(background_scripts) if background_scripts is not None else [
            'bundle/js/common.js', 'bundle/js/background.js',
            'bundleAngular/backgroundAngular.js',
        ]
        manifest['background'] = {
            'scripts': [f'{self.firefox_dir}/{name}' for name in BACKGROUND_SHIMS]
                       + scripts,
            'persistent': False,
        }
        manifest['browser_specific_settings'] = {
            'gecko': {
                'id': self.gecko_id,
                'strict_min_version': self.min_version,
                # AMO requires this since November 2025.  Categories reflect
                # what SIH 2.15.0 actually transmits; see docs/privacy.md.
                'data_collection_permissions': {
                    'required': list(self.data_collection_required),
                    'optional': list(self.data_collection_optional),
                },
            },
        }
        manifest['content_security_policy'] = source.get(
            'content_security_policy',
            {'extension_pages': "script-src 'self'; object-src 'self'"},
        )

        bridge_matches = collect_bridge_matches(source)
        manifest['content_scripts'] = [
            {
                'js': [f'{self.firefox_dir}/dnr-client.js',
                       f'{self.firefox_dir}/bridge-isolated.js'],
                'matches': bridge_matches,
                'all_frames': True,
                'run_at': 'document_start',
            },
            {
                'js': [f'{self.firefox_dir}/bridge-page.js'],
                'matches': bridge_matches,
                'all_frames': True,
                'run_at': 'document_start',
                'world': 'MAIN',
            },
        ] + [dict(entry) for entry in source.get('content_scripts', [])]

        permissions: list[str] = []
        for permission in source.get('permissions', []):
            if permission in _REMOVED_PERMISSIONS:
                continue
            permissions.append(permission)
        if 'webRequest' in permissions and 'webRequestBlocking' not in permissions:
            permissions.insert(permissions.index('webRequest') + 1, 'webRequestBlocking')
        manifest['permissions'] = permissions
        manifest['host_permissions'] = source.get('host_permissions', ['<all_urls>'])

        manifest['web_accessible_resources'] = [{
            'resources': list(_WEB_ACCESSIBLE_RESOURCES),
            'matches': bridge_matches,
        }]
        return manifest

    def _build_mv2(
        self,
        source: Mapping[str, Any],
        background_scripts: Sequence[str] | None,
    ) -> dict[str, Any]:
        """Firefox Manifest V2 for SIH 1.x.

        The old package already targets the stable extension APIs, so the
        manifest is mostly kept as Chrome wrote it: host permissions stay in
        ``permissions``, ``browser_action``/``options_page`` stay where they
        are and the background page remains persistent.  Only the Chrome
        update URL and the MV3-only ``background`` permission are dropped, and
        the compatibility shim is prepended to the background scripts.
        """
        manifest = dict(source)
        manifest.pop('update_url', None)
        manifest.pop('minimum_chrome_version', None)
        manifest['manifest_version'] = 2
        manifest['incognito'] = source.get('incognito', 'spanning')
        manifest['homepage_url'] = self.homepage_url

        background = source.get('background') or {}
        scripts = list(background_scripts) if background_scripts is not None else list(
            background.get('scripts') or ())
        manifest['background'] = {
            'scripts': [f'{self.firefox_dir}/compat.js', *scripts],
            'persistent': bool(background.get('persistent', True)),
        }
        manifest['content_scripts'] = [
            {**entry,
             'js': [f'{self.firefox_dir}/compat.js', *entry.get('js', [])]}
            for entry in source.get('content_scripts', [])
        ]
        manifest['permissions'] = [
            permission for permission in source.get('permissions', [])
            if permission != 'background'
        ]
        manifest['browser_specific_settings'] = {
            'gecko': {
                'id': self.gecko_id,
                'strict_min_version': self.min_version,
                'data_collection_permissions': {
                    'required': list(self.data_collection_required),
                    'optional': list(self.data_collection_optional),
                },
            },
        }
        return manifest

    def write(
        self,
        source: Mapping[str, Any],
        destination: Path,
        background_scripts: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        manifest = self.build(source, background_scripts=background_scripts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open('w', encoding='utf-8', newline='\n') as handle:
            json.dump(manifest, handle, indent=2, ensure_ascii=False)
            handle.write('\n')
        return manifest


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        with path.open('r', encoding='utf-8') as handle:
            data = json.load(handle)
    except FileNotFoundError as error:
        raise PackageError(f'manifest not found: {path}') from error
    except json.JSONDecodeError as error:
        raise PackageError(f'manifest is not valid JSON: {path}: {error}') from error
    if not isinstance(data, dict):
        raise PackageError(f'manifest is not a JSON object: {path}')
    return data


def chrome_origin() -> str:
    return f'chrome-extension://{CHROME_EXTENSION_ID}'
