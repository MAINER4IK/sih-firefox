"""Bump the shim fallback manifest version from 2.15.1 to 2.15.2."""
import io

for path in ('firefox-assets/bridge-page.js', 'firefox-assets/bridge-isolated.js'):
    text = io.open(path, encoding='utf-8').read()
    if '2.15.2' in text:
        print('already', path)
        continue
    if '2.15.1' not in text:
        print('MISS', path)
        continue
    io.open(path, 'w', encoding='utf-8', newline='\n').write(text.replace('2.15.1', '2.15.2'))
    print('bumped', path)
