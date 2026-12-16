"""Build the AMO upload variant of the current Firefox package.

AMO refuses to parse text files larger than 5 MB, and two upstream data payloads
(``cached-key-items.json`` and ``profile_preview.json``) are pure JSON above that
limit.  This script keeps their bytes unchanged but stores them as ``.bin``
binary data and updates the two loader URLs.  ``fetch().json()`` and
``$.getJSON`` parse the body by content, not by file extension, so runtime
behaviour does not change.

Run from the project root after a normal build::

    python dev/amo_build.py
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'firefox-ext'

RENAMES = {
    'assets/data/cached-key-items.json': 'assets/data/cached-key-items.bin',
    'assets/data/profile_preview.json': 'assets/data/profile_preview.bin',
}
REWRITES = {
    'bundle/js/background.js': (
        '/assets/data/cached-key-items.json',
        '/assets/data/cached-key-items.bin',
    ),
    'js/profile.js': (
        'assets/data/profile_preview.json',
        'assets/data/profile_preview.bin',
    ),
}


def main() -> int:
    if not (SOURCE / 'manifest.json').is_file():
        raise SystemExit(f'missing built extension: {SOURCE}')
    manifest = json.loads((SOURCE / 'manifest.json').read_text(encoding='utf-8'))
    version = str(manifest.get('version', '0'))

    output = ROOT / 'artifacts' / 'amo' / f'steam_inventory_helper-{version}'
    archive = ROOT / 'artifacts' / 'amo' / f'steam_inventory_helper-{version}-amo.zip'
    if output.exists():
        shutil.rmtree(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SOURCE, output)

    for old, new in RENAMES.items():
        source = output / old
        target = output / new
        if not source.is_file():
            raise SystemExit(f'missing data file: {source}')
        source.replace(target)

    for relative, (old, new) in REWRITES.items():
        path = output / relative
        text = path.read_text(encoding='utf-8')
        count = text.count(old)
        if count != 1:
            raise SystemExit(f'{relative}: expected 1 occurrence of {old}, got {count}')
        path.write_text(text.replace(old, new), encoding='utf-8', newline='\n')

    for path in output.rglob('*'):
        if not path.is_file():
            continue
        data = path.read_bytes()
        for old in RENAMES:
            if old.encode() in data:
                raise SystemExit(f'{path.relative_to(output)} still references {old}')

    if archive.exists():
        archive.unlink()
    count = 0
    # Fixed timestamp: the AMO archive must hash the same on every rebuild so a
    # reviewer can verify the upload against SHA256SUMS.
    stamp = (2026, 1, 1, 0, 0, 0)
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as bundle:
        for base, dirs, files in os.walk(output):
            dirs.sort()
            for name in sorted(files):
                full = Path(base) / name
                info = zipfile.ZipInfo(full.relative_to(output).as_posix(), date_time=stamp)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                bundle.writestr(info, full.read_bytes())
                count += 1

    print(f'archive: {archive.relative_to(ROOT)}')
    print(f'files: {count}, bytes: {archive.stat().st_size}')
    print(f'sha256: {hashlib.sha256(archive.read_bytes()).hexdigest()}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
