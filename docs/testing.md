# Тестирование

## Быстрый запуск

```powershell
# PowerShell
$env:SIH_SKIP_SLOW_TESTS = "1"
python -m unittest discover -s tests -p "test_*.py"
```

```bash
# bash/zsh
SIH_SKIP_SLOW_TESTS=1 python -m unittest discover -s tests -p "test_*.py"
```

Переменная `SIH_SKIP_SLOW_TESTS=1` пропускает два теста `test_reference.py`,
которые хэшируют 1638 исходных файлов и полностью пересобирают эталон
(около 90 секунд). Полный прогон без переменной — обязательная проверка перед
коммитом.Тесты используют только стандартную библиотеку (`unittest`). `tests/support.py`
добавляет корень проекта в `sys.path`, поэтому `python -m unittest discover -s
tests` работает без установки пакета.

## Состав набора

| Файл | Тестов | Что проверяет |
| --- | ---: | --- |
| `test_version.py` | 7 | разбор 2–4 компонентов, отказ от мусора, числовой порядок, равенство `2.15`/`2.15.0`, `hash`, `at_least/below/between`, сортировка |
| `test_crx.py` | 22 | CRX2/CRX3 заголовки, id из ключа, отказ от не-CRX/неизвестной версии/усечения/не-ZIP, SHA-256 и размер, отсутствие/битый `manifest.json`, CRC-порча, усечённый ZIP, распаковка, traversal, absolute paths, symlink, детектор id/версии |
| `test_downloader.py` | 22 | загрузка и валидация, fallback источников, несовпадение версии/id/SHA-256, HTML при HTTP 200, CRX2, кэш и его повторное использование, битый кэш, `force`, агрегирование причин, URL CWS с версией и без, CRX4Chrome history/detail/`l=`/зеркало, выбор version-specific blob и latest blob |
| `test_manifest.py` | 13 | порядок background-скриптов и шимов, замена DNR-permissions, gecko-метаданные, WAR по origin'ам моста, bridge matches, content scripts, отказ от MV2, детерминированная запись, ошибки загрузки, `split_match`/`normalize_matches`/`collect_bridge_matches`, MV2-манифест |
| `test_patches.py` | 26 | чистые функции URL/`getURL`/messaging/prelude, запись на диск, page-world исключения, SIHID validator/injection, background hooks только в фоновых бандлах, prelude только где нужен, asset fetch/key, SDA, source maps (локальные/внешние/data/битые), CSS-относительность, HTML-идемпотентность и отсутствие `<head>`, три формы `chrome-extension://….concat(...)` из 2.11 |
| `test_engine.py` | 11 | порядок по стадиям, дубли `id`, профили modern/legacy, ослабление enhancement-патчей, обязательный патч без совпадений, необязательный без совпадений, `PatchTargetError`, неожиданная ошибка патча |
| `test_build.py` | 13 | синтетический пакет собирается, манифест на диске, шимы байт-в-байт, Chrome-корневые файлы не копируются, пропавшая цель валит сборку, оставшийся `chrome-extension://` валит сборку, сторонний URL расширения разрешён, фоновые скрипты берутся из `importScripts`, MV2-пакет собирается с профилем `mv2`, детерминизм двух сборок, нет исходника, нет шимов, legacy-профиль |
| `test_history.py` | 5 | список версий, round-trip каталога, upsert/сортировка, честная запись `unavailable`, отсутствующий файл |
| `test_cli.py` | 7 | старые флаги, подкоманда `build`, ненулевой код при проблемах, `report` и JSON, код 2 при отсутствии исходника, порт из локального `.crx` с записью `source: local-file` |
| `test_reference.py` | 2 | SHA-256 всех 1638 файлов `chrome-src/`; полная сборка 2.15.2 сравнивается с 1640-файловым эталоном |

Итого: **128 тестов**. Текущий прогон — 128 OK (2 skipped при
`SIH_SKIP_SLOW_TESTS=1`).

## Матрица требований

| Требование | Где покрыто |
| --- | --- |
| CRX2 и CRX3 | `test_crx.HeaderTests`, `test_downloader.test_crx2_is_accepted` |
| битые/усечённые архивы, CRC | `test_crx.ArchiveTests` |
| извлечение версии | `test_version`, `test_crx.DetectorTests.test_detect_version` |
| SHA-256 | `test_crx.ArchiveTests.test_version_sha_and_size`, downloader mismatch |
| каждый критический патч | `test_patches` (все 12 `id`), `test_build` (обязательные) |
| отсутствие цели | `test_engine`, `test_build.test_missing_required_patch_breaks_the_build`, `test_patches.HtmlPatchTests` |
| генерация манифеста | `test_manifest` (12 тестов) |
| детерминизм | `test_build.test_build_is_deterministic`, `verify-build.mjs` |
| Chrome-исходники не изменились | `test_reference.test_chrome_source_has_not_changed` |
| сравнение сборки | `test_reference.test_build_reproduces_the_2_15_0_reference`, `verify-build.mjs` |

## Эталон и снимки

`tests/fixtures/` содержит два текстовых снимка формата `<sha256>  <path>`:

- `chrome-src.sha256` — 1638 файлов входа;
- `firefox-ext.sha256` — 1640 файлов эталонной сборки.

Снимок — это контракт, а не кэш. `firefox-ext/` в Git не хранится, поэтому
сравнение идёт с хэшами. Пересоздавать снимок можно **только** после
осознанного, проверенного изменения поведения:

```bash
python tests/tools/snapshot.py chrome-src  tests/fixtures/chrome-src.sha256
python tests/tools/snapshot.py firefox-ext tests/fixtures/firefox-ext.sha256
```

Если тест `test_build_reproduces_the_2_15_0_reference` упал — сначала выясните,
какой файл изменился (сообщение печатает первые пять), и только потом думайте о
снимке.

## `tests/verify-build.mjs`

Независимая от Python проверка:

1. собирает пакет дважды во временные каталоги (`python port.py --out ...`);
2. сравнивает SHA-256 каждой пары файлов: сборка A ↔ B и A ↔ `firefox-ext/`;
3. парсит все JS-файлы через `vm.Script` (227 файлов, без запуска node на файл);
4. проверяет инварианты манифеста: MV3, background-порядок, отсутствие DNR,
   gecko-id, WAR-matches, content scripts, версию.

Текущий результат:

```text
build A vs build B: 1640 files, 0 differing, 0 one-sided
build A vs firefox-ext: 1640 files, 0 differing, 0 one-sided
manifest checks: 10 passed, 0 failed
syntax check: 227 JS files, 0 failures
version: 2.15.2 content scripts: 58 matches: 97
OK: reproducible build, identical tree and valid manifest
```

`--skip-rebuild` использует уже собранный `firefox-ext/` (быстро, но не
проверяет детерминизм).

## `web-ext lint`

```bash
npx --yes web-ext@10.10.0 lint --source-dir firefox-ext --output json
```

Текущий результат (совпадает с зафиксированным ранее):

- **2 errors** — `FILE_TOO_LARGE` для `assets/data/profile_preview.json` и
  `assets/data/cached-key-items.json`: лимит парсера линтера на размер файла,
  унаследованный от Chrome-сборки;
- **warnings** — `DANGEROUS_EVAL` 60, `UNSAFE_VAR_ASSIGNMENT` 59,
  `NO_IMPLIED_EVAL` 8, `NO_DOCUMENT_WRITE` 3, `UNSUPPORTED_API` 1
  (`windows.onBoundsChanged`), `KEY_FIREFOX_ANDROID_UNSUPPORTED_BY_MIN_VERSION` 1.

Ни один warning не скрыт и не «вылечен» удалением функциональности. Ошибки
`FILE_TOO_LARGE` не влияют на работу расширения; это ограничение линтера.

## CI

Сейчас CI нет: репозиторий локальный, удалённых прогонов и фальшивого бейджа
«passing» нет. План, когда появится удалённый репозиторий:

```yaml
# .github/workflows/ci.yml (план, не включён)
on: [push, pull_request]
jobs:
  test:
    strategy:
      matrix:
        python: ["3.11", "3.12", "3.13", "3.14"]
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "${{ matrix.python }}" }
      - run: python -m unittest discover -s tests -p "test_*.py"
      - uses: actions/setup-node@v4
        with: { node-version: "22" }
      - run: node tests/verify-build.mjs
```

Локальный аналог для `act` — тот же набор команд; сетевые тесты источников
(CRX4Chrome/CWS) в CI не включаются, потому что зависят от живого сайта. Для
них есть `test_downloader` с фейковым HTTP-клиентом.

## Что не покрыто автоматически

- живой запуск в Firefox (загрузка временного дополнения, popup, SDA, Steam,
  DNR-диагностика) — ручной чек-лист в `FIREFOX-PORT.md`;
- реальные ответы CRX4Chrome/CWS (структура страниц может измениться; источник
  сообщит об этом явной ошибкой);
- исторические версии до фактического прогона `fetch`/`versions`;
- подпись и публикация XPI.
