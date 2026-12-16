"""List changed files between two trees and whether the delta is only a version string."""
import difflib
import io
import os
import sys

a_root, b_root = sys.argv[1], sys.argv[2]
changed = []
for base, _d, files in os.walk(b_root):
    for name in files:
        b = os.path.join(base, name)
        rel = os.path.relpath(b, b_root)
        a = os.path.join(a_root, rel)
        if not os.path.isfile(a):
            continue
        da = open(a, 'rb').read()
        db = open(b, 'rb').read()
        if da != db:
            changed.append((rel.replace(os.sep, '/'), len(da), len(db), da, db))

print('changed:', len(changed))
only_version = 0
for rel, la, lb, da, db in sorted(changed):
    ta = da.decode('utf-8', 'replace').replace('2.15.1', 'X')
    tb = db.decode('utf-8', 'replace').replace('2.15.2', 'X')
    if ta == tb:
        only_version += 1
        continue
    print(f'  REAL {rel} {la}->{lb}')
print('version-only:', only_version)
