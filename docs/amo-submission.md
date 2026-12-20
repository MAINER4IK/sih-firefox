# Публикация в AMO: чек-лист и тексты

Всё, что нужно, чтобы загрузить порт в [addons.mozilla.org](https://addons.mozilla.org/developer/).
Сборка и цифры — от 2026-12-17, версия **2.15.2**.

## 1. Что загружаем

| Поле AMO | Файл | Размер | SHA-256 |
| --- | --- | --- | --- |
| «Upload a file» | `artifacts/amo/steam_inventory_helper-2.15.2-amo.zip` | 72 981 311 байт | `0143c74f…` |
| «Source code» | `artifacts/amo/steam_inventory_helper-2.15.2-source.zip` | ~290 КБ | см. `SHA256SUMS-2.15.2.txt` |

Полные хэши — в `artifacts/amo/SHA256SUMS-2.15.2.txt` (файл пересоздаётся
каждым прогоном). Хэш пакета стабилен от прогона к прогону; хэш архива
исходников меняется вместе с любым файлом в `docs/`, потому что они входят в
архив — берите актуальное значение из `SHA256SUMS`.

Проверки перед загрузкой:

- `web-ext lint` на распакованном AMO-пакете — **0 ошибок**, 135 предупреждений
  (унаследованные `DANGEROUS_EVAL`/`UNSAFE_VAR_ASSIGNMENT`, заглушка
  `windows.onBoundsChanged` и `KEY_FIREFOX_ANDROID_UNSUPPORTED_BY_MIN_VERSION`:
  `data_collection_permissions` поддерживается на Android с 142, а
  `strict_min_version` стоит 140 — предупреждение снимается добавлением
  `browser_specific_settings.gecko_android.strict_min_version: "142.0"`,
  для AMO не блокирует);
- `python -m unittest discover -s tests` — 128 тестов, OK;
- `node tests/verify-build.mjs` — 1640 файлов, 0 отличий, 227 JS без ошибок.

## 2. Важно до отправки: права на код

Пакет — **переупаковка стороннего расширения** Steam Inventory Helper.
`LICENSE` в репозитории покрывает только инструменты порта; `chrome-src/` и
`firefox-ext/` остаются под условиями апстрима. AMO требует, чтобы у
загружающего были права распространять код, и отдельно проверяет
использование чужих торговых марок в названии.

Практические варианты:

1. **С разрешением правообладателя** — публиковать как есть, указав в
   описании, что это неофициальный порт.
2. **Нейтральное название** — «SIH Inventory Tools for Firefox» (или похожее
   без «Steam» и без логотипа Valve) и явная строка «Unofficial port, not
   affiliated with Valve or the SIH authors». Снижает риск отказа по
   trademark/impersonation.
3. **Не публиковать пакет**, а распространять только инструменты порта
   (сборку пользователь делает сам). Тогда AMO не нужен.

Без варианта 1 или 2 отправка, скорее всего, упрётся в ревью. Это решение
владельца репозитория, не техническое.

## 3. Листинг (EN — основное, RU — по желанию)

**Name (EN):** `Steam Inventory Helper for Firefox` *(или нейтральное имя из
п. 2)*

**Name (RU):** `Steam Inventory Helper для Firefox`

**Summary (EN, ≤250):**
`Unofficial Firefox port of Steam Inventory Helper: inventory prices, item details and trade/market status on Steam pages, with SDA (Steam Guard codes and confirmations).`

**Summary (RU, ≤250):**
`Неофициальный порт Steam Inventory Helper для Firefox: цены и суммарная стоимость инвентаря, детали предметов, статусы обменов и торговой площадки, SDA (коды Steam Guard и подтверждения).`

**Description (EN):**

```
Unofficial Firefox port of the Chrome extension Steam Inventory Helper (SIH).

• Inventory: item prices from several marketplaces, total inventory value,
  rarity and trade-lock details right on Steam pages.
• Trade offers: incoming/outgoing offers, their status and history in one
  popup, quick accept/decline.
• Market: sales history, price statistics and quick links for Steam listing
  pages.
• SDA (Steam Desktop Authenticator): import .maFile files, generate Steam Guard
  codes, confirm trades and market listings, optional password encryption and
  multi-account support, optional encrypted cloud backup.
• Profiles and friends: extra stats, inventory previews and reputation data.

The port keeps the same code as the Chrome build. Firefox-specific shims
replace Manifest V3 APIs that Firefox does not implement: service worker →
event page, declarativeNetRequest → blocking webRequest, externally_connectable
→ a postMessage bridge. No remote code is loaded: everything ships in the
package.

Not affiliated with Valve. Steam and the Steam logo are trademarks of Valve
Corporation. The original Chrome extension is published by its authors; this
is an unofficial port.
```

**Description (RU):** перевести тот же текст, сохранив последний абзац о
неофициальности.

**Категории:** `Games` (основная), `Shopping`.

**Теги (≤10):** `steam`, `inventory`, `trade`, `market`, `prices`, `cs2`,
`dota2`, `steam-guard`, `sda`.

**License:** `Proprietary` — код апстрима не под MIT. Инструменты порта под
MIT указаны в исходниках.

**Privacy policy URL:** `docs/privacy.md` этого репозитория, опубликованный
публично (например, GitHub Pages). AMO не принимает листинг с объявленным
сбором данных без ссылки на политику.

**Icons / screenshots:** загрузить `assets/icon128.png` как иконку листинга и
2–5 скриншотов 1280×800: инвентарь с ценами, поповер TRADES, вкладка SDA,
страница магазина с историей продаж.

## 4. Заявление о сборе данных (должно совпасть с манифестом)

В манифесте:

- обязательные: `personallyIdentifyingInfo`, `browsingActivity`, `websiteContent`;
- опциональные: `authenticationInfo`, `technicalAndInteraction`.

Обоснование для ревьюера:

| Категория | Почему |
| --- | --- |
| `personallyIdentifyingInfo` | SteamID, имя профиля и аватар со страниц Steam; e-mail и имя Google-аккаунта — только если пользователь сам вошёл в аккаунт SIH |
| `browsingActivity` | какие страницы Steam/маркетплейсов открыты, чтобы показывать цены и статусы; статистика использования расширения в сервисе SIH |
| `websiteContent` | содержимое страниц Steam (инвентарь, лоты, обмены), необходимое для интерфейса |
| `authenticationInfo` (опц.) | секреты Steam Guard (maFile) для SDA, cookie `sih.login` для облачных функций |
| `technicalAndInteraction` (опц.) | настройки, версия расширения, события интерфейса |

Данные уходят только на перечисленные в политике сервисы (Steam, sih.app,
steaminventoryhelper.com, sihrep.com, площадки-партнёры). Собственных серверов
у порта нет.

## 5. Обоснование разрешений

| Разрешение | Зачем |
| --- | --- |
| `host_permissions: <all_urls>` | расширение работает на доменах Steam и десятках маркетплейсов, список которых меняется без обновления; тот же набор, что в Chrome-сборке |
| `webRequest`, `webRequestBlocking` | замена `declarativeNetRequest` в порте: подстановка `Origin`/`Cookie` для запросов к Steam и `core.sih.app`, блокировка рекламных/партнёрских скриптов по правилам апстрима |
| `cookies` | чтение `sih.login` для облачных функций SIH и cookie Steam для подтверждений |
| `storage`, `unlimitedStorage` | настройки, кэш цен, maFile и история подтверждений (IndexedDB может быть больше 5 МБ) |
| `notifications` | уведомления о новых обменах и подтверждениях (только `type: "basic"`) |
| `alarms` | периодическая проверка подтверждений |
| `activeTab` | открытие страниц настроек/попапа по действию пользователя |
| `management` | проверка наличия конфликтующих расширений (например MarketAPP), как в апстриме |

## 6. Source code (поле «Source code»)

Загрузить `steam_inventory_helper-2.15.2-source.zip`. Внутри:

- `SOURCE-BUILD.md`, `README.md`, `LICENSE`, `pyproject.toml`, `port.py`;
- `sih_firefox/` — сборщик и все патчи (`sih_firefox/patching/`);
- `firefox-assets/` — исходники шимов (`compat.js`, `dnr-client.js`,
  `bridge-isolated.js`, `bridge-page.js`, `prelude.js`);
- `tests/` — тесты и SHA-256 снимки входа/выхода;
- `docs/`, `dev/amo_build.py`, `dev/amo_package.py`.

`chrome-src/` в архив **не включён**: это неизменённый сторонний Chrome-пакет,
его можно получить из Chrome Web Store (`id cmeakgjggjdlcpncigglobpjbkabhmjl`,
версия 2.15.2, SHA-256 `f16b5248…`). В `SOURCE-NOTES.txt` внутри архива эти
данные записаны. Воспроизведение: `python port.py` — 12 именованных патчей,
результат совпадает с загруженным пакетом побайтово (кроме двух JSON, которые
`dev/amo_build.py` переименовывает в `.bin` из-за лимита AMO на текстовые
файлы 5 МБ; байты не меняются).

## 7. Reviewer notes (EN, вставить в поле «Notes to reviewer»)

```
This is an unofficial Firefox port of the Chrome MV3 extension. The package is
built by a scripted, reproducible transformation of the official Chrome Web
Store package (id cmeakgjggjdlcpncigglobpjbkabhmjl, v2.15.2, sha256
f16b5248...). Reproduce with `python port.py`; every transformation is a named
patch in sih_firefox/patching/ and the Firefox shims live in firefox-assets/.

No remote code execution: all scripts are bundled. `eval`/`new Function` usages
come from the upstream minified bundles and never receive network code.

Firefox gaps handled by shims:
- MV3 service worker -> persistent event page (background.scripts);
- declarativeNetRequest -> blocking webRequest listener that applies the same
  header rules (this is why webRequestBlocking is requested);
- externally_connectable -> postMessage bridge between page and content script;
- chrome-extension:// URLs -> moz-extension:// runtime base.

Two upstream JSON payloads (~5.4 MB and ~15.3 MB) are stored as *.bin with
identical bytes because AMO cannot parse text files above 5 MB; the loaders
parse by content, not extension.

The AMO package and its source archive are deterministic; hashes are in
SHA256SUMS-2.15.2.txt.

Known upstream limitations kept as-is: notifications are basic-only (Firefox
has no button actions), some sih.app endpoints check the Chrome extension
origin (the port presents that origin only for core.sih.app requests, as the
Chrome build does).
```

## 8. Чек-лист отправки

1. `python port.py` — сборка 2.15.2.
2. `python dev/amo_package.py` — пакет, исходники, хэши.
3. `npx --yes web-ext@10.10.0 lint --source-dir artifacts/amo/steam_inventory_helper-2.15.2`
   — 0 ошибок.
4. Решить вопрос прав/названия (п. 2).
5. Опубликовать `docs/privacy.md` по публичному URL.
6. Заполнить листинг (п. 3), категории, иконку, скриншоты.
7. Отметить сбор данных как в п. 4.
8. Приложить пакет + исходники, вставить reviewer notes (п. 7).
9. Отправить и дождаться подписи; после публикации обновления идут через AMO
   (id `sih@steaminventoryhelper.firefox`), локальные XPI больше не нужны.

## 9. Автозагрузка в AMO (GitHub Actions)

После публикации GitHub-релиза (`release: published`) workflow `Publish to AMO`
собирает AMO-вариант и архив исходников, проверяет `web-ext lint` (0 ошибок) и
отправляет новую версию в канал `listed` через `web-ext sign` с исходниками.
Ревью AMO асинхронное: версия появится в листинге после одобрения Мозиллой.

Нужны секреты репозитория:

- `AMO_API_KEY` — JWT issuer с https://addons.mozilla.org/developers/credentials/;
- `AMO_API_SECRET` — JWT secret к этому ключу.

Повторный запуск безопасен: workflow сверяет версии в AMO и пропускает уже
загруженную. Ручной запуск: `gh workflow run publish-amo.yml -f version=<версия>`
(версия должна совпадать с `pyproject.toml` и текущим CRX в Chrome Web Store).
