"""Print 2.15.0 references with a little context from tracked markdown/py files."""
import re
import subprocess

files = subprocess.run(['git', 'ls-files', '*.md', '*.py', '*.toml'],
                       capture_output=True, text=True, check=True).stdout.split()
for name in files:
    try:
        text = open(name, encoding='utf-8').read()
    except OSError:
        continue
    for m in re.finditer(r'2\.15\.0', text):
        line_start = text.rfind('\n', 0, m.start()) + 1
        line_end = text.find('\n', m.end())
        line = text[line_start:line_end]
        print(f'{name}: {line.strip()[:170]}')
