<p align="center">
  <img src="docs/banner.svg" alt="SIH-Firefox — Steam Inventory Helper ported to Firefox" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/GitHub-local%20repository-181717?logo=github&logoColor=white" alt="GitHub">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Firefox-140%2B-FF7139?logo=firefoxbrowser&logoColor=white" alt="Firefox 140+">
  <img src="https://img.shields.io/badge/Manifest-V3-4B5563" alt="Manifest V3">
  <img src="https://img.shields.io/badge/License-MIT-22c55e" alt="License MIT">
  <img src="https://img.shields.io/badge/CI-local%20only-94a3b8" alt="CI: local only">
</p>

# SIH-Firefox

**SIH-Firefox** — набор инструментов, который собирает работающий порт расширения
**Steam Inventory Helper** (Chrome, Manifest V3) для **Firefox**. Chrome-исходник
не изменяется: сборщик копирует пакет, применяет именованные патчи и подключает
Firefox-шимы из `firefox-assets/`.

Проект вырос из монолитного `port.py`. Сейчас это Python-пакет `sih_firefox/`
с загрузчиком CRX, парсером CRX2/CRX3, реестром патчей, профилями версий,
генератором манифеста и регрессионными тестами. Старый CLI сохранён:
`python port.py` по-прежнему собирает `firefox-ext/`.

> **Статус 2.15.2.** Сборка воспроизводится побайтово: 1640 файлов,
> 137 391 153 байта, SHA-256 совпадает с зафиксированным эталоном
> (`tests/fixtures/firefox-ext.sha256`). Прогон 128 тестов зелёный.
> 2.15.1 и 2.15.0 (предыдущие эталоны) и более старые версии — в `versions/`.
> Исторические версии: 2.14.10, 2.11.10, 2.11.9 и 2.10.6 портированы из CRX;
> 2.4.15 и 2.3.3 — из полных распакованных снимков на GitHub; 1.7.4, 1.7.5.2 и
> 1.7.5.3 — старые MV2-сборки из CRX4Chrome. Версии 2.10.2 … 2.9.14 помечены
> `failed`, потому что CRX4Chrome ещё показывает страницы версий, но файлы на
> Google CDN отвечают HTTP 400, а зеркало закрыто Cloudflare. Фактический
> статус каждой версии — только в
> [`versions/history.json`](versions/history.json).

## Содержание

- [Что делает проект](#что-делает-проект)
- [Быстрый старт](#быстрый-старт)
- [Команды](#команды)
- [Архитектура](#архитектура)
- [Поддерживаемые версии](#поддерживаемые-версии)
- [Тестирование](#тестирование)
- [Детерминизм и регрессия](#детерминизм-и-регрессия)
- [Ограничения](#ограничения)
- [Структура репозитория](#структура-репозитория)
- [Безопасность и приватность](#безопасность-и-приватность)
- [Лицензия](#лицензия)

## Что делает проект

| Шаг | Компонент | Результат |
| --- | --- | --- |
| 1 | `ExtensionDownloader` + источники CRX | валидированный CRX2/CRX3, SHA-256, id расширения |
| 2 | `CrxArchive` | безопасная распаковка ZIP, проверка CRC и `manifest.json` |
| 3 | `ExtensionVersion` / детектор | корректное сравнение версий и извлечение id из ссылки |
| 4 | `PortBuilder` | копия пакета без Chrome-специфичных корневых файлов |
| 5 | `PatchEngine` + `PatchRegistry` | 12 патчей в детерминированном порядке |
| 6 | `ManifestBuilder` | Firefox-манифест MV3 с `browser_specific_settings` |
| 7 | `ExtensionAnalyzer` | отчёт совместимости без изменения исходников |

Патчи переписывают `chrome-extension://`-URL на runtime-базу, убирают
Chrome-id из `sendMessage`, ставят прелюдию с хелперами, маршрутизируют чтение
ассетов через background, перенаправляют внешние хуки messaging в
compatibility layer, чистят несуществующие source maps и переписывают CSS/HTML.
Каждый патч имеет `id`, описание, стадию, правило применимости и явный
результат. Обязательный патч, не нашедший цели, **валит сборку**, а не оставляет
тихо сломанную функцию.

## Быстрый старт

```bash
# 0. Публичный репозиторий не содержит сторонний chrome-src/: получить его
#    официальным пакетом из Chrome Web Store (без --keep-build сборка
#    соберётся во временный каталог и удалится).
python -m sih_firefox fetch cmeakgjggjdlcpncigglobpjbkabhmjl --version 2.15.2 --keep-build

# 1. Собрать порт в firefox-ext/
python -m sih_firefox build --src versions/2.15.2/chrome-src --out firefox-ext
#    в локальном checkout, где chrome-src/ уже лежит: python port.py

# 2. Загрузить в Firefox для проверки
#    about:debugging#/runtime/this-firefox
#    -> "Load Temporary Add-on..." -> firefox-ext/manifest.json
```

Требуется **Python 3.11+**. Зависимостей нет — только стандартная библиотека.

**Что распространяется, а что нет.** В репозитории — инструменты порта под MIT
(`sih_firefox/`, `port.py`, `firefox-assets/`, `tests/`, `docs/`). Собранные
расширения (`firefox-ext/`, XPI/ZIP) в git не коммитятся: они публикуются в
[GitHub Releases](https://github.com/MAINER4IK/sih-firefox/releases) — текущий
релиз собирает CI из официального CRX, исторические версии — из
`versions/<ver>/chrome-src` (Chrome Web Store отдаёт только актуальную сборку).
Публикация сборок согласована с правообладателем Steam Inventory Helper.

Готовый XPI можно собрать и локально: `python -m sih_firefox build --src chrome-src
--out firefox-ext` и `python dev/mkxpi.py firefox-ext artifacts/steam_inventory_helper-<ver>.xpi`
(локальная сборка, не подписана). Исторические версии 1.7.4, 1.7.5.2, 1.7.5.3,
2.3.3, 2.4.15, 2.10.6, 2.11.10, 2.11.9, 2.14.10, 2.15.0 и 2.15.1 собираются так же
из `versions/<ver>/chrome-src`, их XPI есть в соответствующих релизах;
детерминизм, SHA-256 и результаты lint — в
[`docs/versions.md`](docs/versions.md). Постоянная установка требует отключённой
проверки подписей (Developer Edition / Nightly / ESR); подробнее — в
[`docs/versions.md`](docs/versions.md) и [`FIREFOX-PORT.md`](FIREFOX-PORT.md).

## Релизы

| Релиз | Что внутри |
| --- | --- |
| `v2.15.2` | инструменты 2.15.2; XPI собирает CI из текущего CRX |
| `v2.15.1`, `v2.15.0`, `v2.14.10` | XPI/ZIP + SHA256SUMS, собранные из `versions/<ver>/chrome-src` |
| `v2.11.10`, `v2.11.9`, `v2.10.6`, `v2.4.15`, `v2.3.3` | то же для старых линий |
| `v1.7.5.3`, `v1.7.5.2`, `v1.7.4` | MV2-сборки, структурный порт |

Тег каждой версии отмечает портированную сборку апстрима; дерево инструментов в
репозитории — текущее.

## Команды

`:--src` / `--out` / `--assets` работают и в старом стиле (`python port.py ...`),
и в подкомандах.

```bash
python -m sih_firefox build     --src chrome-src --out firefox-ext [--json build.json]
python -m sih_firefox report    --src chrome-src [--json report.json]
python -m sih_firefox fetch     <link|id|crx-url> [--version 2.14.10] [--keep-build]
python -m sih_firefox versions  [--only 2.15.2,2.15.1] [--skip-existing] [--keep-build]
```

| Команда | Назначение |
| --- | --- |
| `build` | полная сборка пакета, код возврата 1 при проблемах |
| `report` | собирает во временный каталог и печатает отчёт по патчам |
| `fetch` | скачивает CRX по ссылке/id или берёт локальный `.crx`, проверяет его, распаковывает в `versions/<ver>/chrome-src` и анализирует |
| `versions` | обходит список версий, пишет `versions/history.json` |

`fetch` принимает ссылку Chrome Web Store, `chrome-extension://`-URL, голый
32-символьный id или прямой URL `.crx`. Скачивание возможно из Chrome Web Store
(только актуальная версия) и CRX4Chrome (исторические версии). Любой ответ
проверяется как CRX: HTTP 200 с HTML-страницей считается ошибкой.

## Архитектура

```text
port.py / python -m sih_firefox
              │
              ▼
        sih_firefox.cli ──────────────┐
              │                       │
      ┌───────┴────────┐              │
      ▼                ▼              ▼
 crx.*            builder.*      analyzer.*
 downloader →     PortBuilder →  ExtensionAnalyzer
 parser           PatchEngine    CompatibilityReport
 sources          ManifestBuilder
 history          BuildResult
```

| Модуль | Ответственность |
| --- | --- |
| `sih_firefox/cli.py` | разбор аргументов, команды, коды возврата |
| `sih_firefox/crx/parser.py` | CRX2/CRX3, protobuf-заголовок, id из ключа, безопасный ZIP |
| `sih_firefox/crx/sources.py` | единый интерфейс источников: CWS, CRX4Chrome, локальный файл |
| `sih_firefox/crx/downloader.py` | порядок источников, кэш, проверки версии/id/SHA-256 |
| `sih_firefox/crx/history.py` | модель записи версии и каталог `history.json` |
| `sih_firefox/patching/` | контракт патча, конкретные патчи, реестр, профили, движок |
| `sih_firefox/manifest.py` | Firefox-манифест, нормализация match-шаблонов |
| `sih_firefox/builder.py` | копирование, запуск патчей, манифест, post-build проверки |
| `sih_firefox/analyzer.py` | отчёт совместимости и `PatchReport` |
| `sih_firefox/version.py` | неизменяемая сравнимая модель версии |

Подробнее: [`docs/architecture.md`](docs/architecture.md).

## Поддерживаемые версии

Целевая версия — **2.15.2** (эталон); 2.15.1 и 2.15.0 сохранены в `versions/`. Профили патчей:

- `modern` (≥ 2.15.0) — полный набор требований;
- `legacy` (< 2.15.0) — разрешает отсутствие двух enhancement-патчей
  (`assets.fetch-through-background`, `sda.import-diagnostics`).

Список запрошенных исторических версий: 2.14.10, 2.11.10, 2.11.9, 2.10.6,
2.10.2, 2.10.0, 2.9.23 … 2.9.14. Реально портированы **2.14.10, 2.11.10,
2.11.9 и 2.10.6** (2.10.6 — из вручную скачанного CRX4Chrome-файла),
**2.4.15 и 2.3.3** из полных распакованных снимков на GitHub, а также старые
**MV2-версии 1.7.4, 1.7.5.2 и 1.7.5.3** из CRX4Chrome. Остальные записаны как
`failed` с фактическим HTTP-статусом, потому что version-specific blob на
Google CDN отвечает 400, а `crx.php` — 403 (Cloudflare). Исторические версии
можно портировать и из локального файла:
`python -m sih_firefox fetch <path>.crx --keep-build`. Факты
(скачано/распаковано/портируется/нет) хранятся в
[`versions/history.json`](versions/history.json); таблица статусов и
инструкция — в [`docs/versions.md`](docs/versions.md). Недоступная версия
записывается с причиной; успех не выдумывается.

## Тестирование

```bash
# быстрые тесты (без полной пересборки эталона)
$env:SIH_SKIP_SLOW_TESTS = "1"      # PowerShell; bash: export ...
python -m unittest discover -s tests -p "test_*.py"

# весь набор, включая побайтовую сверку с эталоном 2.15.2
python -m unittest discover -s tests -p "test_*.py"

# детерминизм, синтаксис 227 JS-файлов, инварианты манифеста
node tests/verify-build.mjs

# статический анализ расширения
npx --yes web-ext@10.10.0 lint --source-dir firefox-ext
```

Покрыто: CRX2/CRX3, битые/усечённые архивы, CRC, path traversal и symlink,
извлечение id из ссылок, SHA-256, каждый критический патч, отсутствие цели,
генерация манифеста, детерминизм, отсутствие неожиданных изменений Chrome-
исходников и полное сравнение сборки с эталоном.

Текущий прогон: **128 тестов** (включая 2 медленных регрессионных), 0 ошибок;
`verify-build` — 1549 файлов, 0 отличий между двумя сборками и `firefox-ext/`;
`web-ext lint` — 2 `FILE_TOO_LARGE` (данные апстрима) и унаследованные
предупреждения Chrome-кода. Подробнее: [`docs/testing.md`](docs/testing.md).

## Детерминизм и регрессия

- Сборка 2.15.2 обязана совпадать с эталоном **побайтово**. Эталон — не
  gitignored `firefox-ext/`, а SHA-256-снимок
  [`tests/fixtures/firefox-ext.sha256`](tests/fixtures/firefox-ext.sha256)
  (1549 файлов) и снимок исходников
  [`tests/fixtures/chrome-src.sha256`](tests/fixtures/chrome-src.sha256).
- `.gitattributes` содержит `* -text`: checkout не меняет байты Chrome-кода.
- `tests/tools/snapshot.py` пересоздаёт снимок только после осознанного,
  проверенного изменения эталона.

## Ограничения

Основные: блокирующий `webRequest` не умеет ждать готовности правил после
холодного старта; нативный DNR не используется; неполная семантика DNR; серверы
апстрима проверяют Chrome extension ID; кнопки уведомлений в Firefox недоступны;
старые версии (2.10.6 и ниже) больше не отдаются источниками — см.
[`docs/limitations.md`](docs/limitations.md).

## Структура репозитория

```text
sih_firefox/          Python-пакет сборщика (единственная точка логики)
port.py               совместимый CLI-шим
firefox-assets/       standalone JS-шимы (копируются как есть)
chrome-src/           распакованный Chrome-пакет 2.15.2 (вход сборки)
tests/                unittest-набор, support.py, снимки, tools/
docs/                 баннер, архитектура, тестирование, версии, ограничения
versions/             history.json (отслеживается) + скачанные исходники (игнор)
downloads/            кэш CRX (игнорируется)
firefox-ext/          результат сборки (игнорируется)
```

## Безопасность и приватность

Порт не ослабляет проверки и не меняет поведение SIH: телеметрия, Sentry и
облачный бэкап остаются как в апстриме, но зафиксированы в
`data_collection_permissions`. `web_accessible_resources` сужен до origin'ов,
где реально работает мост. Загрузчик CRX не доверяет ни имени файла, ни
HTTP-статусу: проверяются magic, ZIP/CRC, `manifest.json`, версия, id и SHA-256.
Распаковка отклоняет абсолютные пути, `..` и symlink'и.

## Лицензия

MIT — **только для инструментов порта** (`sih_firefox/`, `port.py`, `tests/`,
`dev/`, `firefox-assets/`, `docs/`). Распакованный пакет в `chrome-src/` и
производный `firefox-ext/` остаются под условиями оригинального расширения.
См. [`LICENSE`](LICENSE).
