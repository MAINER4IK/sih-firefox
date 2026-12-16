"""Zip an unpacked extension directory the way web-ext does (manifest at root)."""
import os
import sys
import zipfile

src, out = sys.argv[1], sys.argv[2]
src = os.path.abspath(src)
count = 0
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as z:
    for base, dirs, files in os.walk(src):
        dirs.sort()
        for name in sorted(files):
            full = os.path.join(base, name)
            rel = os.path.relpath(full, src).replace(os.sep, '/')
            z.write(full, rel)
            count += 1
print('wrote {0}: {1} files, {2} bytes'.format(out, count, os.path.getsize(out)))
