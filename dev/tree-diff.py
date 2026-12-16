"""Compare two extension trees (file lists, sizes, hashes)."""
import hashlib
import os
import sys


def walk(root):
    out = {}
    for base, _dirs, files in os.walk(root):
        for name in files:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root).replace(os.sep, '/')
            with open(path, 'rb') as fh:
                out[rel] = (os.path.getsize(path), hashlib.sha256(fh.read()).hexdigest())
    return out


old, new = sys.argv[1], sys.argv[2]
a, b = walk(old), walk(new)
added = sorted(set(b) - set(a))
removed = sorted(set(a) - set(b))
changed = sorted(p for p in set(a) & set(b) if a[p][1] != b[p][1])
print(f'{old}: {len(a)} files, {sum(v[0] for v in a.values())} bytes')
print(f'{new}: {len(b)} files, {sum(v[0] for v in b.values())} bytes')
print(f'added {len(added)}, removed {len(removed)}, changed {len(changed)}')
print('\n-- added (first 40)')
for p in added[:40]:
    print(f'  + {p}  {b[p][0]}')
print('\n-- removed (first 20)')
for p in removed[:20]:
    print(f'  - {p}')
print('\n-- changed (first 40)')
for p in changed[:40]:
    print(f'  ~ {p}  {a[p][0]} -> {b[p][0]}')
