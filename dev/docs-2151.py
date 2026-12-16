"""One-off documentation sweep for the 2.15.1 baseline move."""
import io

PAIRS = {
    'README.md': [
        ('Готовый XPI: `artifacts/steam_inventory_helper-2.15.0.xpi`',
         'Готовый XPI: `artifacts/steam_inventory_helper-2.15.1.xpi`'),
        ('python -m sih_firefox versions  [--only 2.15.0,2.14.10]',
         'python -m sih_firefox versions  [--only 2.15.1,2.15.0]'),
        ('Целевая версия — **2.15.0** (эталон)',
         'Целевая версия — **2.15.1** (эталон); 2.15.0 сохранена в `versions/2.15.0/`'),
        ('включая побайтовую сверку с эталоном 2.15.0',
         'включая побайтовую сверку с эталоном 2.15.1'),
        ('Сборка 2.15.0 обязана совпадать с эталоном **побайтово**',
         'Сборка 2.15.1 обязана совпадать с эталоном **побайтово**'),
        ('chrome-src/           распакованный Chrome-пакет 2.15.0 (вход сборки)',
         'chrome-src/           распакованный Chrome-пакет 2.15.1 (вход сборки)'),
    ],
    'FIREFOX-PORT.md': [
        ('# Steam Inventory Helper 2.15.0 — Firefox port',
         '# Steam Inventory Helper 2.15.1 — Firefox port'),
        ('(1549 файлов; проверяется', '(1640 файлов; проверяется'),
        ('фактическому поведению кода 2.15.0:', 'фактическому поведению кода 2.15.1:'),
        ('включая побайтовую сверку 2.15.0', 'включая побайтовую сверку 2.15.1'),
        ('`verify-build` — 1549 файлов', '`verify-build` — 1640 файлов'),
        ('Поведение 2.15.0 не изменилось: 1549 файлов, 132 611 909 байт',
         'Поведение 2.15.1: 1640 файлов, 137 388 653 байта'),
    ],
    'SOURCE-BUILD.md': [
        ('`steam_inventory_helper-2.15.0-amo.zip`.',
         '`steam_inventory_helper-2.15.1-amo.zip`.'),
        ('The official Steam Inventory Helper 2.15.0 Chrome package',
         'The official Steam Inventory Helper 2.15.1 Chrome package'),
        ('the reference 2.15.0 build', 'the reference 2.15.1 build'),
        ('(1549 files, 132 611 909', '(1640 files, 137 388 653'),
        ('bytes for 2.15.0', 'bytes for 2.15.1'),
        ('`artifacts/amo/steam_inventory_helper-2.15.0-amo.zip`',
         '`artifacts/amo/steam_inventory_helper-2.15.1-amo.zip`'),
        ('rebuild of the 2.15.0 reference', 'rebuild of the 2.15.1 reference'),
        ('(1547 input files)', '(1638 input files)'),
    ],
    'docs/testing.md': [
        ('которые хэшируют 1547 исходных файлов', 'которые хэшируют 1638 исходных файлов'),
        ('SHA-256 всех 1547 файлов `chrome-src/`; полная сборка 2.15.0 сравнивается с 1549-файловым эталоном',
         'SHA-256 всех 1638 файлов `chrome-src/`; полная сборка 2.15.1 сравнивается с 1640-файловым эталоном'),
        ('`chrome-src.sha256` — 1547 файлов входа', '`chrome-src.sha256` — 1638 файлов входа'),
        ('`firefox-ext.sha256` — 1549 файлов эталонной сборки',
         '`firefox-ext.sha256` — 1640 файлов эталонной сборки'),
        ('build A vs build B: 1549 files', 'build A vs build B: 1640 files'),
        ('build A vs firefox-ext: 1549 files', 'build A vs firefox-ext: 1640 files'),
        ('version: 2.15.0 content scripts: 58 matches: 97',
         'version: 2.15.1 content scripts: 58 matches: 97'),
    ],
    'docs/limitations.md': [
        ('Патчи привязаны к минифицированному коду 2.15.0.',
         'Патчи привязаны к минифицированному коду 2.15.1.'),
    ],
    'docs/versions.md': [
        ('разбирать и выдаёт `FILE_TOO_LARGE`. В 2.15.0 два таких файла',
         'разбирать и выдаёт `FILE_TOO_LARGE`. В 2.15.1 два таких файла'),
        ('(1549 файлов). `web-ext lint` на нём',
         '(1640 файлов). `web-ext lint` на нём'),
        ('Канонический `firefox-ext/`, XPI и эталон 2.15.0 при этом не меняются.',
         'Канонический `firefox-ext/`, XPI и эталон 2.15.1 при этом не меняются.'),
        ('(`v=` игнорируется и возвращается 2.15.0)',
         '(`v=` игнорируется и возвращается актуальная сборка)'),
        ('CRX 2.15.0. Поэтому downloader всегда сверяет версию',
         'CRX новейшей версии. Поэтому downloader всегда сверяет версию'),
    ],
    'sih_firefox/crx/history.py': [
        ('# Requested by the project brief, newest first.  2.15.0 is already in\n'
         '# ``chrome-src/`` and is the byte-for-byte regression baseline.',
         '# Requested by the project brief, newest first.  2.15.1 is already in\n'
         '# ``chrome-src/`` and is the byte-for-byte regression baseline.'),
    ],
}

misses = 0
for name, pairs in PAIRS.items():
    text = io.open(name, encoding='utf-8').read()
    for old, new in pairs:
        if old not in text:
            print('MISS', name, '->', old[:70])
            misses += 1
            continue
        text = text.replace(old, new)
    io.open(name, 'w', encoding='utf-8', newline='\n').write(text)
print('misses:', misses)
