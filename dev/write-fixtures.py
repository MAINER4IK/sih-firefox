"""Write tests/fixtures/*.sha256 snapshots for the reference build.

Usage: python dev/write-fixtures.py [chrome-src] [firefox-ext]

Without arguments the local ``chrome-src/`` and ``firefox-ext/`` trees are
used.  The upstream update workflow passes the freshly fetched
``versions/<version>/chrome-src`` and ``versions/<version>/firefox-ext`` trees.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tests'))
from support import hash_tree  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def write(name, tree_root):
    tree = hash_tree(tree_root)
    path = ROOT / 'tests' / 'fixtures' / name
    lines = [f'{digest}  {rel}\n' for rel, digest in sorted(tree.items())]
    path.write_text(''.join(lines), encoding='utf-8', newline='\n')
    print(f'{name}: {len(tree)} files')


if __name__ == '__main__':
    chrome_src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'chrome-src'
    firefox_ext = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / 'firefox-ext'
    write('chrome-src.sha256', chrome_src)
    write('firefox-ext.sha256', firefox_ext)
