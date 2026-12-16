"""Write a sorted ``<sha256>  <path>`` snapshot of a directory tree.

Run this only after an intentional, verified change to the reference tree:

    python tests/tools/snapshot.py firefox-ext tests/fixtures/firefox-ext.sha256
    python tests/tools/snapshot.py chrome-src tests/fixtures/chrome-src.sha256
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path


def hash_tree(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in sorted(root.rglob('*')):
        if path.is_file():
            relative = path.relative_to(root).as_posix()
            result[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory')
    parser.add_argument('output')
    args = parser.parse_args(argv)

    root = Path(args.directory)
    if not root.is_dir():
        parser.error(f'not a directory: {root}')
    hashes = hash_tree(root)
    text = ''.join(f'{digest}  {name}\n' for name, digest in hashes.items())
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8', newline='\n')
    print(f'{len(hashes)} files -> {target}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
