# Steam Inventory Helper 2.15.2 — Firefox port

Порт Chrome-расширения (MV3) на Firefox. Собирается из `chrome-src/` пакетом
`sih_firefox/` в каталог `firefox-ext/`; `port.py` остался тонким совместимым
CLI. Chrome-исходник не изменялся: все отличия — результат работы патчей и шимов
из `firefox-assets/`.

Сборка детерминирована: повторный прогон даёт побайтово тот же каталог
(1640 файлов; проверяется `tests/verify-build.mjs` и
`tests/test_reference.py`).

Архитектура и расширение — [`docs/architecture.md`](docs/architecture.md),
тесты — [`docs/testing.md`](docs/testing.md), версии —
[`docs/versions.md`](docs/versions.md), ограничения —
[`docs/limitations.md`](docs/limitations.md).

## Требования

- Firefox **140+** (десктоп). Минимум поднят со 128: ключ
  `browser_specific_settings.gecko.data_collection_permissions`, обязательный для
  новых публикаций в AMO с 3 ноября 2025, поддерживается с Firefox 140.
  `world: "MAIN"` в content script'ах требует 128, то есть покрыт.
- Firefox для Android не заявлен (манифест не содержит `gecko_android`), поэтому
  установка на Android не предлагается.
- ID дополнения — `sih@steaminventoryhelper.firefox`.

## Установка

### Временная (для проверки)

1. Откройте `about:debugging#/runtime/this-firefox`.
2. «Загрузить временное дополнение…» → выберите `firefox-ext/manifest.json`.
3. Дополнение живёт до перезапуска браузера.

### Постоянная (в своём Firefox)

1. Соберите XPI: `npx web-ext build --source-dir firefox-ext` (или возьмите
   готовый `artifacts/*.xpi`).
2. В `about:config` включите `xpinstall.signatures.required = false`
   (нужен Firefox Developer Edition / Nightly / ESR, в обычном Release
   неподписанные XPI не ставятся).
3. `about:addons` → шестерёнка → «Установить дополнение из файла…» → `.xpi`.

**Важно: доступ к сайтам.** Firefox с версии 127 считает `host_permissions`
в MV3 опциональными: они выдаются на установке (с подтверждением), но не
при копировании XPI в профиль напрямую. Без этого доступа CORS-запросы
страниц расширения (например, popup читает `https://steamcommunity.com/my/`)
блокируются, `webRequest`/`cookies` не работают, и popup навсегда висит на
«Checking authorization…». Если ставили копированием файла, откройте
`about:addons` → Steam Inventory Helper → «Разрешения» и включите доступ
к сайтам (все сайты), затем перезапустите браузер.

## Архитектура

| Файл | Где работает | Роль |
| --- | --- | --- |
| `sih_firefox/` (`PortBuilder`) | сборка | копирование пакета, патчи URL/`getURL`/id, прелюдия, CSS/HTML, манифест |
| `firefox/background-marker.js` | background | ставит `__SIH_FX_BACKGROUND__`; единственный признак «это фоновая страница», по нему `compat.js` ставит DNR-полифилл, а `dnr-client.js` не ставит прокси |
| `firefox/compat.js` | background (+ страницы расширения без DNR) | `chrome↔browser`, уведомления, `management`, стабы событий, DNR-полифилл, asset-кэш, эмуляция `externally_connectable` |
| `firefox/dnr-client.js` | content scripts, страницы расширения | прокси всех вызовов `declarativeNetRequest` в background через порт; переподключается после разрыва |
| `firefox/bridge-isolated.js` | изолированный мир content script | валидирует `postMessage` от страницы и пересылает в background; публикует UUID/base |
| `firefox/bridge-page.js` | MAIN world страницы | подменяет `chrome.runtime` (`sendMessage`, `connect`, `getURL`, `getManifest`, `lastError`) и пересылает через мост |

Прелюдия (`firefox-assets/prelude.js`) вставляется `port.py` в каждый скрипт,
который строит URL расширения или зовёт `getURL`: хелперы `moz-extension://`
базы, asset-чтение через background, совместимость `sendMessage` и `CustomEvent`.

## DNR-полифилл

Firefox имеет собственную реализацию `declarativeNetRequest`, но порт **не
полагается на её наличие**: `port.py` вырезает разрешения `declarativeNetRequest`
и `declarativeNetRequestFeedback`, а `compat.js` всегда ставит свой полифилл в
фоновой странице, независимо от того, виден ли нативный namespace. Если нативный
API всё же существует и его не удаётся заменить, порт громко пишет ошибку,
продолжает регистрировать `webRequest`-слушатели и фиксирует режим `degraded`
в диагностике — молчаливого отключения Origin-фикса больше нет.

Полифилл владеет одной копией правил:

- **dynamic rules** — в `storage.local` под `__sihFxDnrDynamicV2` (как Chrome,
  переживают перезапуск);
- **session rules** — в `storage.session` под `__sihFxDnrSessionV2`
  (в памяти браузера, переживают выгрузку event page, но не перезапуск —
  ровно семантика Chrome). Если `storage.session` недоступен, включается
  `storage.local` и об этом пишется предупреждение в диагностику.

Правила загружаются сразу при старте фоновой страницы; все API-вызовы ждут
`ensureLoaded()`. Блокирующий `webRequest` не умеет ждать Promise, поэтому
запрос, пришедший до окончания загрузки, не модифицируется, но это **не
скрывается**: пишется предупреждение и увеличивается счётчик
`deferredRequests` в диагностике.

Поддерживаются условия: `urlFilter` (включая `||`, `|`, `|`-конец, `*`, `^`),
`regexFilter`, `isUrlFilterCaseSensitive`, `resourceTypes`, `excludedResourceTypes`,
`requestMethods`, `excludedRequestMethods`, `requestDomains`,
`excludedRequestDomains`, `initiatorDomains`, `excludedInitiatorDomains`,
`tabIds`, `excludedTabIds`. Для запросов самой расширения
`initiatorDomains: [chrome.runtime.id]` сопоставляется и с add-on id, и с
UUID `moz-extension://` — без этого cookie-правила SIH не применялись бы.

Поддерживаются действия: `modifyHeaders` (`set`/`append`/`remove`), `block`,
`redirect.url`, `upgradeScheme`, `allow`. Приоритеты и порядок действий —
как в Chrome: `allow > block > redirect/upgradeScheme > modifyHeaders`,
`modifyHeaders` верхних приоритетов применяются, даже если более низкий
приоритет остановил вычисление.

Неподдерживаемое не игнорируется молча: `responseHeaders`, `redirect.transform`,
`redirect.regexSubstitution`, `domainType` и неизвестные ключи попадают в
`unsupported` диагностики и в консоль; такие правила не применяются.
`allowAllRequests` аппроксимируется как `allow` (Chrome умеет распространять
разрешение на подресурсы — это ограничение зафиксировано).

Диагностика доступна в фоновой странице:

```js
self.__SIH_FX_DNR_DIAGNOSTICS__()
// { mode, shadowedNative, sessionStorage, loaded, deferredRequests,
//   listeners, lastError, counts, unsupported }
```

и по порту: `op: '__sihFxDiagnostics'`.

### Origin для `core.sih.app`

Сервер принимает только Chrome-origin (`chrome-extension://cmeak…`): с
`moz-extension://<uuid>` `/get/token` отвечает 500, без Origin — 404. Полифилл
подставляет этот Origin в `onBeforeSendHeaders` **независимо от правил** и до
проверки готовности хранилища, поэтому фикс работает и в первые миллисекунды
после старта фоновой страницы.

## Мост страница ↔ расширение

Протокол: `window.postMessage` (канал `__SIH_FX_BRIDGE_V1__`), валидация
`event.source === window`, `event.origin === location.origin`, известные глаголы
(`cfg`, `sm`, `cn`, `pm`, `pd`, `smr`), ограничение размера 8 МиБ, проверка
типов `rid`/`pid`.

Конфигурация (UUID, `moz-extension://` база, манифест) **пинуется**: первое
валидное сообщение от content script'а применяется, дальнейшие изменения
игнорируются. Если DOM-атрибуты `data-sih-fx-uuid`/`data-sih-fx-base` уже
выставлены изолированным скриптом, конфигурация с другим UUID отклоняется — так
страничный скрипт не может увести `getURL()`/asset-загрузку на чужой origin.

`chrome.runtime.lastError` реализован по-настоящему: выставляется на время
колбэка `sendMessage`/`onDisconnect` и сбрасывается после. Ошибки фоновой
страницы (включая разрыв порта) доходят до страничных интеграций, а не выглядят
как `undefined`-успех. Promise-форма `sendMessage` отклоняется с тем же текстом.

Разбор аргументов соответствует Chrome: `sendMessage(message[, options][, cb])`
и устаревшая форма `sendMessage(extensionId, message[, options][, cb])`; id
срезается только когда он действительно похож на id (32 hex, UUID, add-on id).
`connect` также принимает обе формы.

`chrome.runtime.getManifest()` в MAIN world возвращает реальный манифест,
переданный изолированным скриптом, а не захардкоженную версию.

## Ассеты и таймауты

Страница не может `fetch()`-ить `moz-extension://` (нет CORS-заголовков), поэтому
прелюдия просит текст у background. Теперь:

- кэш на документ (до 256 записей) и общий in-flight Promise на URL;
- кэш в background (пакетные файлы неизменяемы);
- таймаут 5 с вместо 20 с, переопределяется
  `window.__SIH_FX_ASSET_TIMEOUT_MS__` (в пределах 1–30000 мс);
- в тексте ошибки таймаута есть URL — диагностика не теряется.

## Безопасность и приватность

- `web_accessible_resources.matches` сужен с `<all_urls>` до списка origin'ов,
  где реально работает мост (Steam, площадки, `sih.app`, `sihrep.com`,
  `*.steaminventoryhelper.com`). Ресурсы больше не доступны любому сайту.
- Список моста выводится из `content_scripts.matches` + `externally_connectable`
  Chrome-манифеста и дедуплицируется (`https://x/*` отбрасывается, если есть
  `*://x/*`): 97 уникальных шаблонов вместо ручного списка с дублями.
- Мост проверяет origin/канал/глаголы/размеры (см. выше).
- `trust`: страничный скрипт того же origin может вызывать API расширения —
  ровно как в Chrome с `externally_connectable`. Криптографической
  аутентификации страницы не существует; конфигурация пинуется, чтобы нельзя
  было подменить origin расширения.
- `host_permissions: <all_urls>` унаследованы от Chrome-сборки: расширение
  работает на 60+ площадках и читает cookies Steam.
- `notifications`: Firefox поддерживает только `basic`, кнопки отбрасываются
  (один раз пишется предупреждение).
- SDA (Steam Guard) — чувствительные данные: maFile хранятся локально,
  шифруются passkey; облачный бэкап загружает **зашифрованные** maFile в
  `core.sih.app` и только при включённом бэкапе.

## Данные, которые расширение отправляет (AMO)

`browser_specific_settings.gecko.data_collection_permissions` заполнен по
фактическому поведению кода 2.15.2:

```json
"required": ["personallyIdentifyingInfo", "browsingActivity", "websiteContent"],
"optional": ["authenticationInfo", "technicalAndInteraction"]
```

Что найдено в коде и подтверждает категории:

- `stats.steaminventoryhelper.com` — события вида
  `{group:"steam-stat", action:"view", steamId, uid, country, lang, sihVersion}`;
  уходят при работе с SIH-страницами (например, просмотр market beta).
  Это `personallyIdentifyingInfo` (SteamID64, аккаунт SIH), `browsingActivity`
  (какие страницы/функции используются).
- `sihrep.com` — репутационные запросы `getSihRepUsersInfo({steamIds})`, в том
  числе SteamID просматриваемых профилей (`personallyIdentifyingInfo`).
- `api.steaminventoryhelper.com`, `cards.`, `floats.`, `sih.market` — запросы
  данных предметов/цен/флоатов и истории, то есть содержимое посещённых страниц
  (`websiteContent`).
- `core.sih.app` — `/get/token`, `/sih/user`, `/sih/backups/sync`: токен SIH,
  профиль и **зашифрованный** бэкап SDA (`authenticationInfo`). Бэкап
  включается пользователем отдельно (`enabledBackupSDA`), поэтому категория
  заявлена как optional.
- Sentry (`sentry.steaminventoryhelper.com`) — отчёты об ошибках с версией,
  платформой и `userInfo`; это `technicalAndInteraction`, заявлено optional.

**Известное расхождение для ревью AMO:** телеметрия и Sentry в апстриме не
имеют пользовательского выключателя, а `technicalAndInteraction` по схеме AMO
нельзя указать в `required`. Порт не меняет это поведение (нельзя удалять
функциональность), но фиксирует расхождение здесь: перед публикацией нужно либо
добавить в апстрим opt-out телеметрии и отправить `technicalAndInteraction` в
`required` нельзя, либо согласовать формулировку с ревьюерами AMO.
`authenticationInfo` вынесен в optional, потому что Google Sync и бэкап SDA
включаются пользователем.

## Проверка

```bash
python port.py                       # сборка firefox-ext/ (совместимый CLI)
python -m sih_firefox build          # то же через пакет
python -m sih_firefox report         # отчёт без записи дерева
python -m sih_firefox fetch <link|id> --version 2.14.10
python -m sih_firefox versions       # обход версий -> versions/history.json
node --test tests/*.test.mjs         # JS-тесты (vm, без зависимостей)
python -m unittest discover -s tests -p "test_*.py"
node tests/verify-build.mjs          # 2 сборки, SHA-256, манифест, синтаксис
npx web-ext lint --source-dir firefox-ext
npx web-ext build --source-dir firefox-ext
```

Тесты покрывают: установку полифилла при нативном API и при запрете замены,
персистентность dynamic/session-правил, гонку «запрос до загрузки»,
`runtime.lastError` в колбэках и промисах, разбор аргументов `sendMessage`,
пиннинг конфигурации моста, отказ от чужих origin/глаголов/огромных сообщений,
порты, кэш/таймаут/ошибки ассетов, клонирование `CustomEvent`, нормализацию
match-шаблонов и поля манифеста.

Текущий прогон: 159 тестов (31 JS + 128 Python), все зелёные; `node --check` —
227 JS, 0 ошибок; `verify-build` — 1640 файлов, 0 отличий между двумя сборками
и деревом `firefox-ext/`.

`web-ext lint` (10.10.0) на финальной сборке:

- **2 errors** — `FILE_TOO_LARGE` для `assets/data/profile_preview.json` (14,6 МБ)
  и `assets/data/cached-key-items.json` (5,1 МБ). Это лимит парсера линтера на
  размер файла, унаследованный от Chrome-сборки; к работе дополнения отношения
  не имеет.
- **warnings**: `DANGEROUS_EVAL` 60, `UNSAFE_VAR_ASSIGNMENT` 59,
  `NO_IMPLIED_EVAL` 8, `NO_DOCUMENT_WRITE` 3 — унаследованы от Chrome-кода;
  `UNSUPPORTED_API` 1 — `windows.onBoundsChanged` в `bundle/js/background.js`
  (в `compat.js` есть заглушка события); `KEY_FIREFOX_ANDROID_UNSUPPORTED_BY_MIN_VERSION`
  1 — манифест намеренно desktop-only, а линтер всё равно проверяет ключ для
  Android-таргета (лечится только ложным заявлением поддержки Android 142+).

Ни один warning не скрыт и не «залечен» удалением функциональности. В
частности, `DANGEROUS_EVAL` — код апстрима, который выполняется и в Chrome.

## Остающиеся ограничения

1. **Блокирующий слушатель не может отложить запрос.** Если запрос придёт
   раньше, чем `storage` вернёт правила после холодного старта фоновой страницы,
   он пройдёт без модификации; это видно в `deferredRequests` и в консоли.
   Окно — доли миллисекунд, но детерминированно закрыть его в Firefox нельзя.
2. **Нативный DNR не используется.** Если Firefox когда-нибудь сделает
   namespace незаменяемым, порт перейдёт в `degraded`: правила, добавленные
   расширением, уйдут в нативный API, а Origin-фикс и собственные правила
   останутся в `webRequest`. Это отражено в диагностике и консоли.
3. **Неполная семантика DNR.** Нет `responseHeaders`, `domainType`,
   `redirect.transform`/`regexSubstitution`; `allowAllRequests` — как `allow`.
   Такие правила пропускаются с записью в `unsupported`.
4. **Origin-подмена `core.sih.app`** — договорённость с чужим сервером. Если
   сервер начнёт проверять что-то ещё, Google Sync/облако сломаются.
5. **Серверные проверки Chrome extension ID** на `steaminventoryhelper.com` и
   партнёрских площадках не обходятся: в Firefox другой ID и UUID.
6. **Кнопки в уведомлениях** недоступны (только `basic`).
7. **`externally_connectable`** эмулируется протоколом сообщений; если страница
   ждёт синхронного ответа или использует API вне `chrome.runtime.*`, поведение
   может отличаться.
8. **Chrome/Edge-специфичные API** (`identity.getAuthToken`, `sidePanel`,
   `offscreen`, `scripting.registerContentScripts`) в исходнике не используются;
   при появлении потребуется шим.
9. **Lint-ограничения**: `FILE_TOO_LARGE` — размер данных апстрима; Android-
   предупреждение — следствие desktop-only манифеста.
10. **Живой прогон в Firefox** в рамках этого прохода не выполнялся: проверки —
    юнит-тесты, детерминированная сборка, `web-ext lint`, статический анализ.
    Прежний живой прогон (Nightly 163, BiDi) относится к порту до этих правок;
    после изменений DNR/моста его нужно повторить вручную по чек-листу ниже.

### Чек-лист живого прогона после правок

1. `about:debugging` → временное дополнение → `firefox-ext/manifest.json`.
2. Popup: TRADES/FAVORITES/MARKET грузятся; SDA импорт maFile, TOTP,
   шифрование/разблокировка.
3. Google Sync: `BACKGROUND_SDA_CHECK_AUTH` → `success:true`.
4. Steam: инвентарь и маркет — content scripts, цены, отсутствие ошибок
   `SIHLang is not defined`.
5. В консоли фоновой страницы:
   `__SIH_FX_DNR_DIAGNOSTICS__()` → `mode:"polyfill"`, `loaded.dynamic/session:true`,
   `deferredRequests` не растёт на обычных запросах.
6. `core.sih.app`-запросы содержат `Origin: chrome-extension://cmeak…`
   (вкладка Network фоновой страницы).

## Git

Репозиторий инициализирован с `.gitignore` и `.gitattributes`:

- игнорируются `firefox-ext/` (генерируется), `artifacts/`, `downloads/`,
  `versions/*/chrome-src/`, `versions/*/firefox-ext/`, профили и логи стенда
  (`dev/dev/`, `dev/firefox-ext-debug/`, `dev/artifacts-debug/`,
  `dev/bidi-out/`, `dev/*.log`, `dev/*.jsonl`, `dev/chrome-ext.zip`,
  `dev/lint.json`), `__pycache__/`, `*.pyc`, `.venv/`, `node_modules/`;
- `.gitattributes` содержит `* -text`, чтобы checkout не менял байты
  Chrome-исходников и сборка оставалась воспроизводимой на Windows и Unix;
- отслеживаются `sih_firefox/`, `port.py`, `firefox-assets/`, `chrome-src/`,
  `tests/`, `docs/`, `versions/history.json`, `pyproject.toml`, `README.md`,
  `LICENSE`, `dev/*.mjs`, `dev/*.ps1`, документация.

## Сборка

```bash
python port.py                 # chrome-src/ -> firefox-ext/ (совместимо)
python -m sih_firefox build    # то же через пакет
node --check <каждый js>       # 227 файлов, 0 ошибок
node tests/verify-build.mjs    # детерминизм + SHA-256 + манифест
npx web-ext lint --source-dir firefox-ext
npx web-ext build --source-dir firefox-ext
```

Сборка падает с ненулевым кодом, если ожидаемый патч-таргет исчез (изменился
минифицированный код), если в пакете нет обязательного файла или если после
сборки остались неучтённые `chrome-extension://`. Это сделано специально:
пропущенный патч раньше приводил к тихо неработающей функции.

## Что изменилось в рефакторинге

- Монолитный `port.py` разложен на пакет `sih_firefox/`: загрузчик CRX, парсер
  CRX2/CRX3, модель версии, реестр/движок патчей, профили, генератор манифеста,
  анализатор, каталог версий, CLI. `port.py` — тонкий шим.
- Убрано глобальное состояние: ошибки, лог, пути и кэш файлов принадлежат
  конкретной сборке (`BuildLogger`, `PackagePaths`, `PatchContext`).
- Патч — объект с `id`, стадией, применимостью и явным результатом; пропавшая
  цель обязательного патча валит сборку.
- Добавлены источники CRX (CWS, CRX4Chrome, локальный файл), проверки версии,
  id и SHA-256, безопасная распаковка, каталог `versions/history.json`.
- 128 Python-тестов (плюс 31 JS), включая побайтовую сверку 2.15.2 и проверку
  неизменности Chrome-исходников; снимки SHA-256 вместо gitignored сборки.
- Документация: `README.md`, `docs/architecture.md`, `docs/testing.md`,
  `docs/versions.md`, `docs/limitations.md`, `docs/banner.svg`, `pyproject.toml`,
  `LICENSE`.
- Поведение 2.15.2: 1640 файлов, 137 391 153 байта, 12 патчей,
  1919 совпадений — побайтово как до рефакторинга.
