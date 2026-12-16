"""Show where $J is assigned (content scripts, not the page-world *.script.js)."""
import os
import re
import sys

root = sys.argv[1]
pat = re.compile(r'[^\w$.]$J\s*(=|:)|\$J\s*=\s*')
for base, dirs, files in os.walk(root):
    for name in files:
        if not name.endswith('.js') or name.endswith('.script.js'):
            continue
        if 'siteExt' in base.replace(os.sep, '/'):
            continue
        path = os.path.join(base, name)
        text = open(path, encoding='utf-8', errors='replace').read()
        for m in pat.finditer(text):
            start = max(0, m.start() - 160)
            print(f'{os.path.relpath(path, root)}: ...{text[start:m.end() + 120]}...'.replace('\n', ' '))
