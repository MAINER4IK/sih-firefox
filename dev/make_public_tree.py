"""Materialise the public (tooling-only) tree: tracked files minus upstream code.

Usage: python dev/make_public_tree.py <dest>
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDE_PREFIXES = (
    'chrome-src/',
    'firefox-ext/',
    'artifacts/',
    'web-ext-artifacts/',
    'downloads/',
    'versions/',
)
EXCLUDE_FILES = {'web-ext-lint.json'}


def main() -> int:
    if len(sys.argv) < 2:
        raise SystemExit('usage: make_public_tree.py <dest>')
    dest = Path(sys.argv[1]).resolve()
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)

    files = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True,
                           text=True, check=True).stdout.splitlines()
    copied = 0
    for relative in files:
        if relative.startswith(EXCLUDE_PREFIXES) or relative in EXCLUDE_FILES:
            continue
        source = ROOT / relative
        if not source.is_file():
            continue
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied += 1
    print(f'copied {copied} files to {dest}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
