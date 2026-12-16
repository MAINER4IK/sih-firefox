# Архитектура

## Цели

1. **Один процесс сборки, ноль глобального состояния.** Два `PortBuilder` в одном
   процессе не должны делить ошибки, лог или кэш.
2. **Патч — это объект с контрактом.** `id`, описание, стадия, применимость,
   обязательность, явный `PatchOutcome`. Пропавшая цель обязательного патча —
   ошибка сборки.
3. **Источник данных не доверенный.** CRX проверяется по magic, ZIP/CRC,
   `manifest.json`, версии, extension id и SHA-256, независимо от HTTP-статуса.
4. **Повторяемость.** Один и тот же вход даёт побайтово тот же выход; это
   проверяется снимком SHA-256, а не «на глаз».
5. **Расширяемость без правок ядра.** Новая версия — профиль; новый патч —
   класс; новый источник CRX — реализация `CrxSource`.

## Слои

```text
┌────────────────────────────────────────────────────────────────────┐
│ cli.py, __main__.py, port.py          интерфейс, коды возврата      │
├────────────────────────────────────────────────────────────────────┤
│ builder.py        analyzer.py         сценарии: собрать / оценить  │
├────────────────────────────────────────────────────────────────────┤
│ patching/  manifest.py  build_result.py   правила и результаты      │
├────────────────────────────────────────────────────────────────────┤
│ crx/ (parser, sources, downloader, history, detector)               │
├────────────────────────────────────────────────────────────────────┤
│ version.py  paths.py  constants.py  log.py  errors.py  основа       │
└────────────────────────────────────────────────────────────────────┘
```

Зависимости направлены вниз. `patching` не знает про CLI; `crx` не знает про
патчи; `builder` не печатает сам, а получает `BuildLogger`.

## Модули

### `sih_firefox/version.py`

`ExtensionVersion` — frozen dataclass с `total_ordering`. Версия — 1–4 числовых
компонента (`2.15.0`, `2.14.10.0`). Сравнение числовое, хвостовые нули
игнорируются (`2.15 == 2.15.0`), хэш согласован с `__eq__`. Строковое сравнение
(`2.9.10 < 2.9.9`) не используется нигде.

### `sih_firefox/paths.py`

`PackagePaths` — frozen dataclass с абсолютными путями одного запуска:
`root`, `source_dir`, `output_dir`, `assets_dir`, `firefox_dir`. Создаётся
через `PackagePaths.create(...)`, относительные пути разрешаются от `root`.
Никаких модульных `ROOT`/`DST`.

### `sih_firefox/log.py`

`BuildLogger` — обычный dataclass: поток вывода, флаг `verbose`, списки
`errors` и `warnings`. `stdout_logger()` и `silent_logger()` — фабрики для CLI и
тестов. Ошибки не «летят» в глобальный список: они принадлежат конкретной
сборке.

### `sih_firefox/errors.py`

| Исключение | Когда |
| --- | --- |
| `SihFirefoxError` | база для всего |
| `PackageError` | исходник отсутствует/неполный/неподдерживаемый |
| `VersionError` | версию или id невозможно разобрать |
| `CrxError` | CRX/ZIP битый, небезопасный или без `manifest.json` |
| `DownloadError` | скачать не удалось или метаданные не совпали |
| `PatchError` | патч упал неожиданно |
| `PatchTargetError` | обязательный патч не нашёл цель |
| `BuildError` | сборка завершилась, но пакет непригоден |

### `sih_firefox/crx/parser.py`

- `parse_crx(bytes) -> CrxHeader` читает `Cr24`, версию 2/3, границы заголовка;
  для CRX3 разбирает protobuf вручную (`_iter_fields`, wire types 0/1/2/5).
- Extension id выводится из публичного ключа: `SHA-256(key)[:16]`, каждый
  nibble → `a`–`p`. Для CRX3 id дополнительно сверяется с `CrxSignedHeader`,
  если он есть.
- `CrxArchive` держит байты, заголовок, `sha256`, `size`. `verify()` проверяет
  центральный каталог и CRC каждого файла, наличие `manifest.json` в корне.
- `extract()` отклоняет абсолютные пути, `..`, пустые сегменты, drive-буквы и
  symlink'и; пишет только внутрь целевого каталога.

### `sih_firefox/crx/sources.py`

`CrxSource` — абстрактный контракт `fetch(CrxRequest, HttpClient) -> FetchedCrx`.
`HttpClient` — протокол с одним `get`; `UrllibHttpClient` ограничивает размер
ответа (по умолчанию 512 МиБ) и превращает сетевые ошибки в `DownloadError`.

| Источник | Поведение |
| --- | --- |
| `ChromeWebStoreSource` | `update2/crx`, только актуальная версия; `v=` принимается, но Google его игнорирует |
| `Crx4ChromeSource` | extensions page → `/history/<n>/` → `/crx/<n>/` → `go.php?l=<URL>` или прямой `googleusercontent`/`crx.php` |
| `LocalFileSource` | уже скачанный файл |

`default_sources(local)` — CWS, затем CRX4Chrome; локальный файл, если задан,
идёт первым.

### `sih_firefox/crx/downloader.py`

`ExtensionDownloader.fetch(request, expected_sha256=None, force=False)`:

1. читает кэш `<cache>/<id>-<version>.crx`, если он есть и проходит проверки;
2. иначе перебирает источники; каждый ответ оборачивается в `CrxArchive`,
   `verify()` и `_validate()` (версия, id, SHA-256);
3. пишет кэш атомарно (`.part` + `os.replace`).

Кэш не является доверенным: битый файл удаляется и скачивается заново.

### `sih_firefox/crx/detector.py`

`extract_extension_id` понимает `chrome-extension://<id>/...`, путь
`webstore/detail/.../<id>`, query `?id=` / `?x=`, голый id. `detect_version`
читает `manifest.json`.

### `sih_firefox/crx/history.py`

`VersionRecord` — запись каталога: версия, статус, id, SHA-256, размер,
источник, URL, время, пути CRX/исходника/сборки, анализ, сборка, заметки.
`HistoryCatalog` читает/пишет `versions/history.json` (schema 1), сортирует
новые версии первыми, `upsert` заменяет запись по версии.

Статусы: `pending`, `unavailable`, `downloaded`, `ported`, `failed`.

### `sih_firefox/patching/base.py`

- `PatchStage(IntEnum)`: `JAVASCRIPT=10`, `ASSETS=20`, `DIAGNOSTICS=30`,
  `SOURCEMAPS=40`, `CSS=50`, `HTML=60`.
- `Patch` — ABC: `id`, `description`, `stage`, `required`, `applies_to(version)`,
  `apply(context) -> PatchOutcome`.
- `FilePatch` — читает файлы по суффиксам, вызывает `transform`, пишет только
  изменившиеся файлы, собирает `matches` и `changed_files`.
- `RegexFilePatch` — список `(pattern, replacement)`.
- `PatchContext` — пути, логгер, исходный манифест, версия, прелюдия. Кэширует
  **сырые байты** файлов на время одной сборки; запись обновляет кэш. Это
  убирает повторные чтения в нескольких проходах (на Windows доминировало
  открытие файлов), не ломая строгий/loose-разбор.

### `sih_firefox/patching/js.py`, `web.py`

Конкретные патчи. Порядок и байты сохранены из монолитного `port.py`:
URL → `getURL` → messaging id → SIHID validator → SIHID injection → background
hooks → прелюдия, затем ассеты, SDA-диагностика, source maps, CSS, HTML.

`BackgroundHooksPatch` работает только с `BACKGROUND_BUNDLES`
(`bundle/js/background.js`, `bundleAngular/backgroundAngular.js`). `Html`-патч
поднимает `PatchTargetError`, если `dist/index.html` есть, но без `<head>`.

### `sih_firefox/patching/registry.py`

`PatchRegistry` хранит упорядоченный список и профили, запрещает дубли `id`.
`required_in(patch, version)` учитывает `required` патча и
`VersionProfile.optional_patches`.

| Профиль | Условие | Ослабляет |
| --- | --- | --- |
| `modern` | `>= 2.15.0` | — |
| `mv2` | `< 2.0.0` | URL/SIHID/messaging/page-world/CSS/HTML-патчи, которых нет в Manifest V2-коде |
| `legacy` | `< 2.15.0` | `assets.fetch-through-background`, `sda.import-diagnostics` |

Профили проверяются по порядку, поэтому `mv2` стоит перед `legacy` и забирает
1.x. `ManifestBuilder` для MV2 сохраняет `browser_action`/`options_page`,
host-permissions и persistent background, добавляет `firefox/compat.js` в
background и content scripts.

`build_default_registry()` — единственное место, где собирается рабочий набор.
Порядок регистрации определяет порядок выполнения внутри стадии.

### `sih_firefox/patching/engine.py`

`PatchEngine.run(context)` идёт по `registry.select(version)`, сортирует по
`stage` и применяет патчи. `PatchTargetError` и прочие `PatchError` собираются
в `run.errors`, остальные патчи всё равно выполняются: одна сломанная цель не
скрывает остальные. `PatchRun` даёт `outcome(id)`, `matches`, `errors`.

### `sih_firefox/manifest.py`

`ManifestBuilder.build(source_manifest)`:

- отвергает не-MV3;
- `background.scripts` = `background-marker.js`, `compat.js`, `dnr-client.js`,
  затем Chrome-бандлы из `importScripts` исходного service worker (у старых
  версий без Angular — только `bundle/js/common.js` и
  `bundle/js/background.js`); `persistent: false`;
- убирает `background`, `declarativeNetRequest`, `declarativeNetRequestFeedback`,
  добавляет `webRequest`, `webRequestBlocking`;
- `browser_specific_settings.gecko` с id, `strict_min_version`, категориями
  `data_collection_permissions`;
- `web_accessible_resources.matches` = origin'ы моста;
- первый content script — bridge (isolated, `document_start`), второй — page
  bridge (`world: MAIN`), дальше исходные Chrome content scripts.

`collect_bridge_matches` объединяет `content_scripts.matches` и
`externally_connectable.matches`, нормализует схемы (`https://x/*`
отбрасывается при наличии `*://x/*`) и дедуплицирует.

### `sih_firefox/builder.py`

`PortBuilder.build(paths, version=None) -> BuildResult`:

1. проверяет существование исходника и читает его манифест;
2. `_copy_tree`: удаляет старый выход, копирует всё, кроме `SKIP_ROOT`, и
   ставит шимы в `<out>/firefox/`;
3. создаёт `PatchContext` и запускает `PatchEngine`;
4. пишет Firefox-манифест;
5. `_check_package`: обязательные файлы, поиск оставшихся
   `chrome-extension://` вне разрешённых мест;
6. собирает статистику и возвращает `BuildResult` (версия, манифест, патчи,
   файлы, байты, ошибки, предупреждения, время).

`BuildResult.ok` = нет ошибок. `errors` — объединение ошибок патчей и
post-build проверок.

### `sih_firefox/analyzer.py`

`ExtensionAnalyzer.analyze(source, assets)` запускает **настоящую** сборку во
временный каталог и превращает результат в `CompatibilityReport`: версия,
профиль, ok, размер исходника, `manifest_version`, permissions, `PatchReport[]`
(`applied` / `optional-missing` / `missing` / `failed`), оставшиеся Chrome-only
маркеры, шимы, ошибки. Числа отчёта не могут разойтись с поведением сборки,
потому что это одна и та же сборка; исходное дерево не изменяется.

### `sih_firefox/cli.py`

`main(argv)` поддерживает `build`, `report`, `fetch`, `versions`. Если первый
аргумент не команда и не `-h/--help`, вставляется `build`: старый вызов
`python port.py --src ... --out ...` продолжает работать. Коды возврата:
`0` успех, `1` сборка/анализ с проблемами, `2` ошибка входа (нет каталога,
скачать не удалось).

## Поток сборки

```text
manifest.json ──parse──> ExtensionVersion
      │
      ├─ copy tree (skip _metadata, service-worker.js, rules.json, manifest.json)
      │        └─ copy firefox-assets/*.js -> firefox/
      ▼
PatchContext ──> PatchEngine.run ──> PatchRun
      │
      ▼
ManifestBuilder.write ──> <out>/manifest.json
      │
      ▼
post-build checks ──> BuildResult
```

## Поток загрузки

```text
link/id ──detector──> extension_id
                    │
CrxRequest(id, version?)
                    │
     ┌──────────────┴──────────────┐
     ▼                             ▼
cache hit? ──yes──> validate ──ok──> return
     │no
     ▼
for source in sources:
    fetch -> CrxArchive -> verify -> validate(version,id,sha256)
     │
     ▼
atomic cache write -> DownloadedCrx
     │
     ▼
extract -> versions/<ver>/chrome-src -> analyze -> history.json
```

## Как расширять

**Новый патч.** Наследуйте `Patch` или `FilePatch`, задайте `id`, `stage`,
`required`, реализуйте `apply`/`transform`, зарегистрируйте в
`build_default_registry()` в нужном месте порядка. Добавьте тест на цель и на
отсутствие цели. Если патч нужен только части версий — переопределите
`applies_to(version)`.

**Новая версия/поколение.** Добавьте `VersionProfile` с `applies` и
`optional_patches`, положите его в `PatchRegistry.profiles` (порядок важен:
первый подходящий выигрывает), зафиксируйте реальный результат прогона в
`versions/history.json`.

**Новый источник CRX.** Реализуйте `CrxSource.fetch`, верните `FetchedCrx` с
байтами, URL и именем. Никакой источник не решает, что загрузка успешна:
решение принимает `ExtensionDownloader` после `CrxArchive.verify()`.

## Принятые решения

- **Почему не один большой класс.** Копирование, патчи, манифест, CRX и отчёт
  меняются по разным причинам и тестируются по отдельности; SRP здесь не
  формальность.
- **Почему dataclass, а не pydantic.** Нулевые зависимости и stdlib-тесты;
  валидация всё равно живёт в конструкторах/парсерах, где есть контекст.
- **Почему минимальный protobuf-парсер.** Нужны только поля ключа, подписи и
  signed header; тащить protobuf-рантайм ради 40 строк незачем.
- **Почему кэш сырых байтов.** Профилирование показало, что 75 из 80 секунд
  сборки уходило на повторные `open()` одних и тех же бандлов. Кэш — свойство
  одного `PatchContext`, а не глобальное состояние.
- **Почему `port.py` остался.** Внешние скрипты и документация ссылаются на
  него; шим в 10 строк дешевле, чем ломать совместимость.
