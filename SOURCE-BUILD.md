# Source and build instructions for the AMO submission

This archive contains the complete input and tooling needed to reproduce
`steam_inventory_helper-2.15.2-amo.zip`.

## What is included

| Path | Contents |
| --- | --- |
| `chrome-src/` | The official Steam Inventory Helper 2.15.2 Chrome package, exactly as shipped (unpacked). It is minified upstream; no unminified upstream source exists. |
| `sih_firefox/` | The Firefox port builder: CRX parser, patch registry and patches, manifest builder, CLI. Readable Python, no third-party dependencies. |
| `firefox-assets/` | Standalone Firefox shims and the runtime prelude added by the port. |
| `dev/amo_build.py` | Produces the AMO upload variant (large JSON payloads stored as `.bin`). |
| `dev/mkxpi.py` | Small ZIP helper used for release artifacts. |
| `port.py` | Thin compatibility wrapper for the old CLI. |
| `tests/` | Regression tests and SHA-256 snapshots of the input and the reference 2.15.2 build. |
| `docs/` | Architecture, version catalog, limitations, testing and this document. |
| `pyproject.toml`, `LICENSE`, `README.md` | Package metadata and license. |

The port does not contain a readable original of the SIH application logic: the
Chrome package is distributed only in minified form. The archive therefore
provides the exact upstream input plus every transformation the port applies,
so the submitted package can be reproduced and audited.

## Requirements

- Python 3.11 or newer.
- No third-party Python packages are required.
- A normal build needs no network access.

## Build the Firefox package

From the archive root:

```bash
python -m sih_firefox build --src chrome-src --out firefox-ext
```

This writes the Firefox extension to `firefox-ext/` (1640 files, 137 391 153
bytes for 2.15.2). The build is deterministic: running it twice produces
identical SHA-256 for every file.

## Build the AMO upload variant

```bash
python dev/amo_build.py
```

This writes `artifacts/amo/steam_inventory_helper-2.15.2-amo.zip`. The only
difference from `firefox-ext/` is that two upstream JSON payloads larger than
5 MB are stored as `assets/data/*.bin` and their two loader URLs are updated;
the bytes of the payloads and all runtime behaviour are unchanged. AMO refuses
to parse text files above 5 MB.

## Verification

```bash
python -m unittest discover -s tests -p "test_*.py"
```

The full suite includes a byte-for-byte rebuild of the 2.15.2 reference and the
SHA-256 snapshot check of `chrome-src/` (1638 input files). `tests/fixtures/`
contains both snapshots.

## Changes made by the port

The port only:

- rewrites `chrome-extension://` URLs and `chrome.runtime.getURL()` calls to the
  Firefox runtime base;
- drops the Chrome extension id from messaging calls;
- reroutes external messaging hooks through the compatibility layer;
- inserts the runtime prelude where those helpers are used;
- removes stale source-map references;
- rewrites CSS `url()` references and injects a compatibility shim into
  `dist/index.html`;
- writes a Firefox manifest with `browser_specific_settings.gecko` and the
  background/content-script compatibility shims.

No application logic, pricing logic or network endpoint was changed.

## Third-party code

The package bundles upstream third-party libraries, including jQuery 1.10.2,
Vue, Highcharts, Flicking, json2 and DOMPurify. Their `eval`, `Function`,
`innerHTML` and `document.write` uses produce the AMO warnings; they are
pre-existing upstream code, not additions of the port.

## License

The original Steam Inventory Helper code and assets remain the property of
their authors and are not relicensed by this port. The port tooling in
`sih_firefox/`, `firefox-assets/` and `dev/` is MIT-licensed; see `LICENSE` and
`docs/limitations.md`.
