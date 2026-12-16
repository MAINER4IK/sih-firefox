"""Write tests/fixtures/*.sha256 snapshots for the reference build."""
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


write('chrome-src.sha256', ROOT / 'chrome-src')
write('firefox-ext.sha256', ROOT / 'firefox-ext')
