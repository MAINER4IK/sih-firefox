"""Small comment fixes after the 2.15.1 move."""
import io

edits = [
    ('sih_firefox/patching/js.py',
     'Every regex here was verified against SIH 2.15.0.',
     'Every regex here was verified against SIH 2.15.0 and 2.15.1.'),
    ('sih_firefox/patching/registry.py',
     '"""The complete 2.15.0 patch set, in execution order."""',
     '"""The complete patch set of the 2.15 line, in execution order."""'),
]

for path, old, new in edits:
    text = io.open(path, encoding='utf-8').read()
    if old not in text:
        print('MISS', path)
        continue
    io.open(path, 'w', encoding='utf-8', newline='\n').write(text.replace(old, new))
    print('ok', path)
