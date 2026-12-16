"""Shared helpers for the test suite: synthetic sources, CRX builders, hashing."""

from __future__ import annotations

import hashlib
import io
import json
import struct
import sys
import zipfile
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sih_firefox.constants import CHROME_EXTENSION_ID  # noqa: E402
from sih_firefox.crx.parser import extension_id_from_key  # noqa: E402
from sih_firefox.log import BuildLogger, silent_logger  # noqa: E402
from sih_firefox.patching.base import PatchContext  # noqa: E402
from sih_firefox.paths import PackagePaths  # noqa: E402
from sih_firefox.version import ExtensionVersion  # noqa: E402

ASSETS = ROOT / 'firefox-assets'
CHROME_SRC = ROOT / 'chrome-src'

# --- synthetic Chrome package ---------------------------------------------

APP_JS = '''"use strict";
var base="chrome-extension://".concat(chrome.runtime.id,"/assets/");
var icon=chrome.runtime.getURL("assets/icon.svg");
chrome.runtime.sendMessage(SIHID,{type:"ping"});
var valid=/^[a-p]{32}$/;
var id=`${chrome.runtime.id}`;
function load(o){return(yield fetch(o)).text()}
const n=e.replace(/\\.svg$/,"");
text:n("sda.status_messages.import_failed")
//# sourceMappingURL=app.js.map
'''

BACKGROUND_JS = '''"use strict";
chrome.runtime.onMessageExternal.addListener(function(){});
chrome.runtime.onMessageExternal.removeListener(function(){});
chrome.runtime.onConnectExternal.addListener(function(){});
chrome.webRequest.onBeforeSendHeaders.addListener(fn,{urls:["<all_urls>"]},["blocking","requestHeaders","extraHeaders"]);
var u="chrome-extension://".concat(SIHID,"/bg");
'''

BACKGROUND_ANGULAR_JS = '''"use strict";
chrome.runtime.onConnectExternal.addListener(function(){});
'''

COMMON_JS = 'var common=1;\n'

CSS = '.icon{background:url("chrome-extension://__MSG_@@extension_id__/assets/x.svg")}\n'

INDEX_HTML = ('<!doctype html>\n<html><head><meta charset="utf-8">'
              '<title>SIH</title></head><body></body></html>\n')


def sample_manifest(version: str = '2.15.0', **overrides: Any) -> dict[str, Any]:
    manifest: dict[str, Any] = {
        'manifest_version': 3,
        'name': 'Steam Inventory Helper',
        'short_name': 'SIH',
        'description': '__MSG_extension_description__',
        'default_locale': 'en',
        'version': version,
        'icons': {'128': 'assets/icon128.png'},
        'action': {'default_title': 'SIH', 'default_popup': 'html/tradeoffers.html'},
        'options_ui': {'page': 'dist/index.html', 'open_in_tab': True},
        'permissions': ['notifications', 'alarms', 'storage', 'unlimitedStorage',
                        'background', 'webRequest', 'declarativeNetRequest',
                        'declarativeNetRequestFeedback', 'cookies', 'activeTab',
                        'management'],
        'host_permissions': ['<all_urls>'],
        'content_scripts': [
            {'js': ['js/a.js'],
             'matches': ['*://steamcommunity.com/*', 'https://sih.app/*']},
        ],
        'externally_connectable': {
            'matches': ['https://steamcommunity.com/*',
                        'https://api.steaminventoryhelper.com/*',
                        'https://sih.app/*', 'https://sihrep.com/*'],
        },
    }
    manifest.update(overrides)
    return manifest


def write_tree(root: Path, files: Mapping[str, str | bytes]) -> None:
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding='utf-8', newline='')


def synthetic_source(root: Path, version: str = '2.15.0', **overrides: Any) -> Path:
    """A tiny but complete Chrome package that satisfies every required patch."""
    write_tree(root, {
        'manifest.json': json.dumps(sample_manifest(version, **overrides), indent=2),
        'js/app.js': APP_JS,
        'bundle/js/common.js': COMMON_JS,
        'bundle/js/background.js': BACKGROUND_JS,
        'bundleAngular/backgroundAngular.js': BACKGROUND_ANGULAR_JS,
        'css/app.css': CSS,
        'dist/index.html': INDEX_HTML,
        'assets/icon128.png': b'\x89PNG\r\n\x1a\n',
    })
    return root


def make_paths(root: Path, source: Path, output: Path) -> PackagePaths:
    return PackagePaths.create(
        root=root,
        source_dir=source,
        output_dir=output,
        assets_dir=ASSETS,
    )


def patch_context(
    root: Path,
    files: Mapping[str, str | bytes],
    version: str = '2.15.0',
    logger: BuildLogger | None = None,
) -> PatchContext:
    output = root / 'out'
    output.mkdir(parents=True, exist_ok=True)
    write_tree(output, files)
    paths = make_paths(root, root / 'src', output)
    return PatchContext(
        paths=paths,
        logger=logger or silent_logger(),
        source_manifest=sample_manifest(version),
        version=ExtensionVersion.parse(version),
        prelude=(ASSETS / 'prelude.js').read_text(encoding='utf-8'),
    )


# --- hashing --------------------------------------------------------------


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_tree(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in sorted(root.rglob('*')):
        if path.is_file():
            relative = path.relative_to(root).as_posix()
            result[relative] = sha256_bytes(path.read_bytes())
    return result


# --- CRX builders ---------------------------------------------------------


def make_zip(files: Mapping[str, str | bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            data = content.encode('utf-8') if isinstance(content, str) else content
            archive.writestr(name, data)
    return buffer.getvalue()


def manifest_zip(version: str = '2.15.0', **overrides: Any) -> bytes:
    return make_zip({'manifest.json': json.dumps(sample_manifest(version, **overrides))})


def _varint(value: int) -> bytes:
    result = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            result.append(byte | 0x80)
        else:
            result.append(byte)
            return bytes(result)


def _field_bytes(number: int, payload: bytes) -> bytes:
    return _varint((number << 3) | 2) + _varint(len(payload)) + payload


def make_crx2(payload: bytes, public_key: bytes = b'crx2-test-public-key',
              signature: bytes = b'crx2-signature') -> bytes:
    return (b'Cr24' + struct.pack('<I', 2)
            + struct.pack('<I', len(public_key)) + struct.pack('<I', len(signature))
            + public_key + signature + payload)


def make_crx3(payload: bytes, public_key: bytes = b'crx3-test-public-key',
              signature: bytes = b'crx3-signature') -> bytes:
    crx_id = bytes.fromhex(sha256_bytes(public_key))[:16]
    proof = _field_bytes(1, public_key) + _field_bytes(2, signature)
    signed_header = _field_bytes(1, crx_id)
    header = _field_bytes(2, proof) + _field_bytes(10000, signed_header)
    return b'Cr24' + struct.pack('<I', 3) + struct.pack('<I', len(header)) + header + payload


def crx_for(version: str = '2.15.0', *, kind: int = 3, public_key: bytes | None = None,
            **overrides: Any) -> bytes:
    payload = manifest_zip(version, **overrides)
    if kind == 2:
        return make_crx2(payload, public_key or b'crx2-test-public-key')
    return make_crx3(payload, public_key or b'crx3-test-public-key')


def expected_id(public_key: bytes) -> str:
    return extension_id_from_key(public_key)


# --- misc -----------------------------------------------------------------

LINK = f'https://chromewebstore.google.com/detail/steam-inventory-helper/{CHROME_EXTENSION_ID}'
