"""Publish the prebuilt per-version XPIs as GitHub releases.

Run after the release workflow exists on the default branch?  No: run BEFORE
pushing it, so the historical `release: published` events do not trigger an
automatic (and impossible) rebuild from the Chrome Web Store, which only serves
the current version.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = 'MAINER4IK/sih-firefox'
TARGET = 'main'

VERSIONS = [
    ('2.15.1', ''),
    ('2.15.0', ''),
    ('2.14.10', ''),
    ('2.11.10', ''),
    ('2.11.9', ''),
    ('2.10.6', ''),
    ('2.4.15', ''),
    ('2.3.3', ''),
    ('1.7.5.3', 'MV2. Структурный порт: живой прогон на страницах Steam 2018 года не выполнялся.'),
    ('1.7.5.2', 'MV2. Структурный порт: живой прогон на страницах Steam 2018 года не выполнялся.'),
    ('1.7.4', 'MV2. Структурный порт: живой прогон на страницах Steam 2018 года не выполнялся.'),
]

NOTES = """## Steam Inventory Helper {version} для Firefox

Порт Chrome-сборки SIH {version}, собранный штатным сборщиком из
`versions/{version}/chrome-src`. `.zip` побайтово совпадает с `.xpi`.

**Файлы**

- `steam_inventory_helper-{version}.xpi` — не подписан;
- `steam_inventory_helper-{version}.zip` — тот же архив;
- `SHA256SUMS-{version}.txt`.

**Установка**

1. `about:debugging#/runtime/this-firefox` → «Load Temporary Add-on…» →
   `manifest.json` внутри XPI (временная) — либо
2. Developer Edition / Nightly / ESR с `xpinstall.signatures.required=false` →
   `about:addons` → «Установить дополнение из файла…».

Тег `v{version}` отмечает портированную версию апстрима; инструменты порта в
репозитории — текущие (2.15.2). {extra}
"""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    for version, extra in VERSIONS:
        folder = ROOT / 'versions' / version / 'artifacts'
        xpi = folder / f'steam_inventory_helper-{version}.xpi'
        zip_path = folder / f'steam_inventory_helper-{version}.zip'
        if not xpi.is_file():
            print(f'skip {version}: no xpi')
            continue
        if not zip_path.is_file():
            print(f'skip {version}: no zip')
            continue
        sums = folder / f'SHA256SUMS-{version}.txt'
        with sums.open('w', encoding='utf-8', newline='\n') as handle:
            for path in (xpi, zip_path):
                handle.write(f'{sha256(path)}  {path.name}\n')

        notes = ROOT / 'artifacts' / 'release' / f'NOTES-{version}.md'
        notes.parent.mkdir(parents=True, exist_ok=True)
        notes.write_text(NOTES.format(version=version, extra=extra), encoding='utf-8')

        tag = f'v{version}'
        print(f'== {tag}: {xpi.stat().st_size} bytes')
        result = subprocess.run(
            ['gh', 'release', 'create', tag,
             '--repo', REPO,
             '--target', TARGET,
             '--title', f'SIH {version} — Firefox port',
             '--notes-file', str(notes),
             str(xpi), str(zip_path), str(sums)],
            text=True, capture_output=True)
        print(result.stdout.strip() or result.stderr.strip())
        if result.returncode != 0:
            print(f'failed {tag}')
            return result.returncode
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
