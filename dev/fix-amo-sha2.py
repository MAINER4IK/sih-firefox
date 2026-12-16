"""Refresh the AMO figures in docs/versions.md."""
import io
import re

path = 'docs/versions.md'
text = io.open(path, encoding='utf-8').read()
pattern = re.compile(r'\(2\.15\.2: 1640 файлов, [\d ]+ байт, SHA-256 `[^`]*`\)')
replacement = '(2.15.2: 1640 файлов, 72 981 311 байт, SHA-256 `0143c74f…`)'
new, count = pattern.subn(replacement, text)
if count != 1:
    raise SystemExit(f'expected one AMO line, replaced {count}')
io.open(path, 'w', encoding='utf-8', newline='\n').write(new)
print('ok')
