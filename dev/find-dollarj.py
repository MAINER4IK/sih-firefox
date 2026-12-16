"""Find $J references per file (outside siteExt bundles)."""
import os
import re
import sys

roots = sys.argv[1:] or ['.']
pattern = re.compile(r'\$J')
for root in roots:
    print('==', root)
    for base, dirs, files in os.walk(root):
        if 'siteExt' in base.replace(os.sep, '/'):
            continue
        for name in files:
            if not name.endswith('.js'):
                continue
            path = os.path.join(base, name)
            try:
                text = open(path, encoding='utf-8', errors='replace').read()
            except OSError:
                continue
            n = len(pattern.findall(text))
            if n:
                print(f'  {n:4} {os.path.relpath(path, root)}')
