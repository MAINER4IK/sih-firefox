"""Build the AMO submission kit for the current Firefox package.

Outputs under ``artifacts/amo/``:

* ``steam_inventory_helper-<ver>-amo.zip``    - the package to upload;
* ``steam_inventory_helper-<ver>-source.zip`` - source archive for the
  "Source code" field (build tooling, shims, tests, docs);
* ``SHA256SUMS-<ver>.txt``                    - hashes of everything above.

The package itself is produced by ``dev/amo_build.py``; run this script from
the project root after a normal ``python port.py`` build::

    python dev/amo_package.py
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'artifacts' / 'amo'

# Source archive layout: build tooling, port shims, tests and documentation.
# The upstream Chrome package (chrome-src/) is NOT included: it is unmodified
# third-party code that AMO can fetch from the Web Store (id + version + hash
# are recorded below and in docs/amo-submission.md).
SOURCE_PATHS = (
    'SOURCE-BUILD.md',
    'README.md',
    'LICENSE',
    'pyproject.toml',
    'port.py',
    'sih_firefox',
    'firefox-assets',
    'tests',
    'docs',
    'dev/amo_build.py',
    'dev/amo_package.py',
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def write_source_archive(target: Path, version: str, crx: dict | None) -> int:
    count = 0
    stamp = (2026, 1, 1, 0, 0, 0)
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as bundle:
        def add(path: Path, relative: str) -> None:
            nonlocal count
            info = zipfile.ZipInfo(relative, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            bundle.writestr(info, path.read_bytes())
            count += 1

        for relative in SOURCE_PATHS:
            base = ROOT / relative
            if base.is_file():
                add(base, relative)
                continue
            for directory, dirs, files in os.walk(base):
                dirs[:] = sorted(d for d in dirs if d != '__pycache__')
                for name in sorted(files):
                    if name.endswith('.pyc'):
                        continue
                    full = Path(directory) / name
                    add(full, full.relative_to(ROOT).as_posix())
        note = [
            'AMO source archive for the Steam Inventory Helper Firefox port.',
            '',
            f'Package version: {version}',
            'Build: python port.py  (see SOURCE-BUILD.md)',
            'Package for upload: steam_inventory_helper-%s-amo.zip' % version,
            '',
            'The upstream Chrome extension is unmodified third-party code and is',
            'not included here. It is the official Chrome Web Store build:',
            '  extension id: cmeakgjggjdlcpncigglobpjbkabhmjl',
            f'  version:      {version}',
        ]
        if crx:
            note += [
                f'  size:         {crx.get("size")} bytes',
                f'  sha256:       {crx.get("sha256")}',
            ]
        note += [
            '',
            'The Firefox-specific code is in firefox-assets/ (runtime shims) and',
            'sih_firefox/ (patch definitions and build); every transformation the',
            'build applies to the upstream files is a named patch in',
            'sih_firefox/patching/.',
            '',
        ]
        note_info = zipfile.ZipInfo('SOURCE-NOTES.txt', date_time=stamp)
        note_info.compress_type = zipfile.ZIP_DEFLATED
        note_info.external_attr = 0o644 << 16
        bundle.writestr(note_info, '\n'.join(note))
        count += 1
    return count


def main() -> int:
    manifest = json.loads((ROOT / 'firefox-ext' / 'manifest.json').read_text(encoding='utf-8'))
    version = str(manifest['version'])

    print('[1/3] building the AMO package')
    result = subprocess.run([sys.executable, str(ROOT / 'dev' / 'amo_build.py')], cwd=ROOT)
    if result.returncode != 0:
        return result.returncode

    package = OUT / f'steam_inventory_helper-{version}-amo.zip'
    source = OUT / f'steam_inventory_helper-{version}-source.zip'

    crx = None
    history = ROOT / 'versions' / 'history.json'
    if history.is_file():
        for record in json.loads(history.read_text(encoding='utf-8'))['versions']:
            if record.get('version') == version:
                crx = record
                break

    print('[2/3] writing the source archive')
    files = write_source_archive(source, version, crx)
    print(f'archive: {source.relative_to(ROOT)}')
    print(f'files: {files}, bytes: {source.stat().st_size}')

    print('[3/3] hashes')
    lines = []
    for path in (package, source):
        digest = sha256(path)
        lines.append(f'{digest}  {path.name}')
        print(f'{digest}  {path.name}  ({path.stat().st_size} bytes)')
    xpi = ROOT / 'artifacts' / f'steam_inventory_helper-{version}.xpi'
    if xpi.is_file():
        digest = sha256(xpi)
        lines.append(f'{digest}  {xpi.name}')
        print(f'{digest}  {xpi.name}  ({xpi.stat().st_size} bytes)')
    if crx:
        lines.append(f'{crx["sha256"]}  upstream-crx-{version}.crx  ({crx["size"]} bytes)')
    (OUT / f'SHA256SUMS-{version}.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'written: artifacts/amo/SHA256SUMS-{version}.txt')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
