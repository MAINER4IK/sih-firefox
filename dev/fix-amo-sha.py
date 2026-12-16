"""Fill the AMO size/sha placeholders in docs/versions.md."""
import io
import re

path = 'docs/versions.md'
text = io.open(path, encoding='utf-8').read()

pattern = re.compile(r'\(2\.15\.2: 1640 файлов, [\d ]+ байт, SHA-256 `[^`]*`\)')
replacement = '(2.15.2: 1640 файлов, 72 983 249 байт, SHA-256 `59ae1188…`)'
new, count = pattern.subn(replacement, text)
if count == 0:
    raise SystemExit('AMO line not found')
io.open(path, 'w', encoding='utf-8', newline='\n').write(new)
print('updated', count, 'placeholder left:', '__AMO_SHA__' in new)
