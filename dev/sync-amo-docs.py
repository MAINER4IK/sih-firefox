"""Sync the AMO package/source figures in the docs."""
import io
import re

replacements = [
    ('docs/amo-submission.md',
     re.compile(r'`artifacts/amo/steam_inventory_helper-2\.15\.2-source\.zip` \| [\d ]+ байт \| `[^`]*`'),
     '`artifacts/amo/steam_inventory_helper-2.15.2-source.zip` | 294 679 байт | `6ce901a2…`'),
    ('docs/versions.md',
     re.compile(r'\(2\.15\.2: 1640 файлов, [\d ]+ байт, SHA-256 `[^`]*`\)'),
     '(2.15.2: 1640 файлов, 72 981 311 байт, SHA-256 `0143c74f…`)'),
]

for path, pattern, replacement in replacements:
    text = io.open(path, encoding='utf-8').read()
    new, count = pattern.subn(replacement, text)
    if count != 1:
        raise SystemExit(f'{path}: expected 1 replacement, got {count}')
    io.open(path, 'w', encoding='utf-8', newline='\n').write(new)
    print('ok', path)
