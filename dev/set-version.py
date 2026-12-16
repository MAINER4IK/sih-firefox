"""Align the tooling project version with the ported upstream release."""
import io

path = 'pyproject.toml'
text = io.open(path, encoding='utf-8').read()
old = 'version = "0.1.0"'
new = 'version = "2.15.2"'
if old not in text:
    raise SystemExit('version line not found')
io.open(path, 'w', encoding='utf-8', newline='\n').write(text.replace(old, new, 1))
print('ok')
