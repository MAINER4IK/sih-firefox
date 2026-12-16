"""Per-directory summary of a tree diff."""
import hashlib
import os
import sys
from collections import Counter


def walk(root):
    out = {}
    for base, _dirs, files in os.walk(root):
        for name in files:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root).replace(os.sep, '/')
            with open(path, 'rb') as fh:
                out[rel] = hashlib.sha256(fh.read()).hexdigest()
    return out


def area(rel):
    return rel.split('/')[0] if '/' in rel else '(root)'


a, b = walk(sys.argv[1]), walk(sys.argv[2])
buckets = Counter()
for p in set(b) - set(a):
    buckets[(area(p), 'added')] += 1
for p in set(a) - set(b):
    buckets[(area(p), 'removed')] += 1
for p in set(a) & set(b):
    if a[p] != b[p]:
        buckets[(area(p), 'changed')] += 1
for (name, kind), n in sorted(buckets.items()):
    print(f'{name:12} {kind:8} {n}')
