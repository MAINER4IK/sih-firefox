"""Zip an unpacked extension directory the way web-ext does (manifest at root).

Fixed timestamps: the same tree always produces the same archive, so a release
asset can be checked against the SHA256SUMS file.
"""
import os
import sys
import zipfile

src, out = sys.argv[1], sys.argv[2]
src = os.path.abspath(src)
count = 0
stamp = (2026, 1, 1, 0, 0, 0)
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as z:
    for base, dirs, files in os.walk(src):
        dirs.sort()
        for name in sorted(files):
            full = os.path.join(base, name)
            rel = os.path.relpath(full, src).replace(os.sep, '/')
            info = zipfile.ZipInfo(rel, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, open(full, 'rb').read())
            count += 1
print('wrote {0}: {1} files, {2} bytes'.format(out, count, os.path.getsize(out)))
