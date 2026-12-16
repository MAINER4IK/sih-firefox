"""Documentation sweep for the 2.15.2 baseline move."""
import io

PAIRS = {
    'README.md': [
        ('> **Статус 2.15.1.** Сборка воспроизводится побайтово: 1640 файлов,\n'
         '> 137 388 653 байта,',
         '> **Статус 2.15.2.** Сборка воспроизводится побайтово: 1640 файлов,\n'
         '> 137 391 153 байта,'),
        ('> 2.15.0 (предыдущий эталон) и более старые версии — в `versions/`.',
         '> 2.15.1 и 2.15.0 (предыдущие эталоны) и более старые версии — в `versions/`.'),
        ('`artifacts/steam_inventory_helper-2.15.1.xpi`',
         '`artifacts/steam_inventory_helper-2.15.2.xpi`'),
        ('[--only 2.15.1,2.15.0]', '[--only 2.15.2,2.15.1]'),
        ('Целевая версия — **2.15.1** (эталон); 2.15.0 сохранена в `versions/2.15.0/`.',
         'Целевая версия — **2.15.2** (эталон); 2.15.1 и 2.15.0 сохранены в `versions/`.'),
        ('побайтовую сверку с эталоном 2.15.1', 'побайтовую сверку с эталоном 2.15.2'),
        ('- Сборка 2.15.1 обязана совпадать с эталоном **побайтово**.',
         '- Сборка 2.15.2 обязана совпадать с эталоном **побайтово**.'),
        ('Chrome-пакет 2.15.1 (вход сборки)', 'Chrome-пакет 2.15.2 (вход сборки)'),
    ],
    'FIREFOX-PORT.md': [
        ('# Steam Inventory Helper 2.15.1 — Firefox port',
         '# Steam Inventory Helper 2.15.2 — Firefox port'),
        ('кода 2.15.1:', 'кода 2.15.2:'),
        ('побайтовую сверку 2.15.1', 'побайтовую сверку 2.15.2'),
        ('Поведение 2.15.1: 1640 файлов, 137 388 653 байта',
         'Поведение 2.15.2: 1640 файлов, 137 391 153 байта'),
    ],
    'SOURCE-BUILD.md': [
        ('`steam_inventory_helper-2.15.1-amo.zip`.', '`steam_inventory_helper-2.15.2-amo.zip`.'),
        ('Steam Inventory Helper 2.15.1 Chrome package', 'Steam Inventory Helper 2.15.2 Chrome package'),
        ('the reference 2.15.1 build', 'the reference 2.15.2 build'),
        ('(1640 files, 137 388 653', '(1640 files, 137 391 153'),
        ('bytes for 2.15.1)', 'bytes for 2.15.2)'),
        ('`artifacts/amo/steam_inventory_helper-2.15.1-amo.zip`',
         '`artifacts/amo/steam_inventory_helper-2.15.2-amo.zip`'),
        ('rebuild of the 2.15.1 reference', 'rebuild of the 2.15.2 reference'),
    ],
    'docs/testing.md': [
        ('полная сборка 2.15.1 сравнивается', 'полная сборка 2.15.2 сравнивается'),
        ('version: 2.15.1 content scripts', 'version: 2.15.2 content scripts'),
    ],
    'docs/limitations.md': [
        ('минифицированному коду 2.15.1.', 'минифицированному коду 2.15.2.'),
    ],
    'docs/versions.md': [
        ('разбирать и выдаёт `FILE_TOO_LARGE`. В 2.15.1 два таких файла',
         'разбирать и выдаёт `FILE_TOO_LARGE`. В 2.15.2 два таких файла'),
        ('(2.15.1: 1640 файлов, 72 982 659 байт, SHA-256 `26ab4516…`)',
         '(2.15.2: 1640 файлов, 72 983 318 байт, SHA-256 `__AMO_SHA__`)'),
        ('Канонический `firefox-ext/`, XPI и эталон 2.15.1 при этом не меняются.',
         'Канонический `firefox-ext/`, XPI и эталон 2.15.2 при этом не меняются.'),
    ],
    'sih_firefox/crx/history.py': [
        ('2.15.1 is already in', '2.15.2 is already in'),
    ],
    'sih_firefox/patching/js.py': [
        ('verified against SIH 2.15.0 and 2.15.1.', 'verified against SIH 2.15.0 through 2.15.2.'),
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
