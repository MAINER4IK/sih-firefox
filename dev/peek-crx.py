"""Peek at a CRX: print header info, manifest version and name."""
import json
import struct
import sys
import zipfile

path = sys.argv[1]
data = open(path, 'rb').read()
magic = data[:4]
if magic != b'Cr24':
    print('not a CRX:', magic)
    sys.exit(1)
version, header_len = struct.unpack('<II', data[4:12])
print('crx version:', version, 'header_len:', header_len, 'file size:', len(data))
zip_start = 12 + header_len
with zipfile.ZipFile(__import__('io').BytesIO(data[zip_start:])) as z:
    names = z.namelist()
    manifest = json.loads(z.read('manifest.json').decode('utf-8'))
    print('files:', len(names))
    print('manifest version:', manifest.get('version'), 'name:', manifest.get('name'))
    print('has bundle/js/background.js:', 'bundle/js/background.js' in names)
