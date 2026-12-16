"""Command line interface: build, report, fetch and the version sweep.

``port.py --src ... --out ...`` keeps working as a thin wrapper around
``main()``; the subcommands add the packaging features.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from .analyzer import CompatibilityReport, ExtensionAnalyzer, build_report
from .builder import PortBuilder
from .constants import CHROME_EXTENSION_ID
from .crx import (
    KNOWN_VERSIONS,
    STATUS_FAILED,
    STATUS_PORTED,
    STATUS_UNAVAILABLE,
    CrxArchive,
    CrxRequest,
    ExtensionDownloader,
    HistoryCatalog,
    LocalFileSource,
    VersionRecord,
    detect_extension_id,
    extract_extension_id,
    utc_now,
)
from .errors import DownloadError, SihFirefoxError, VersionUnavailableError
from .log import BuildLogger, stdout_logger
from .paths import PackagePaths
from .version import ExtensionVersion

ROOT = Path(__file__).resolve().parent.parent
COMMANDS = ('build', 'report', 'fetch', 'versions')


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _logger(args: argparse.Namespace) -> BuildLogger:
    return stdout_logger(verbose=getattr(args, 'verbose', False))


def _root(args: argparse.Namespace) -> Path:
    return Path(getattr(args, 'root', None) or ROOT).resolve()


def _paths(args: argparse.Namespace, root: Path) -> PackagePaths:
    return PackagePaths.create(
        root=root,
        source_dir=args.src,
        output_dir=args.out,
        assets_dir=args.assets,
    )


def _relative(root: Path, path: Path | str | None) -> str | None:
    if path is None:
        return None
    candidate = Path(path)
    try:
        return candidate.resolve().relative_to(root).as_posix()
    except (ValueError, OSError):
        return str(candidate)


def _write_json(path: str | Path | None, data: Any) -> None:
    if not path:
        return
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n',
                      encoding='utf-8')


def _build_summary(result: Any) -> dict[str, Any]:
    summary = result.to_dict()
    summary.pop('source_dir', None)
    summary.pop('output_dir', None)
    return summary


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------


def _build_command(args: argparse.Namespace) -> int:
    root = _root(args)
    logger = _logger(args)
    paths = _paths(args, root)
    try:
        result = PortBuilder(logger=logger).build(paths)
    except SihFirefoxError as error:
        logger.error(str(error))
        return 2

    _write_json(args.json, result.to_dict())

    if result.stats:
        print('[done] SIH {} -> {} ({} files, {:,} bytes) in {:.1f}s'.format(
            result.version, _relative(root, result.output_dir),
            result.stats.files, result.stats.bytes, result.seconds))
    if not result.ok:
        print('\n[failed] {} build problem(s), the package is not usable:'.format(
            len(result.errors)))
        for message in result.errors:
            print('        - ' + message)
        return 1
    print('[done] load firefox-ext/ in Firefox (about:debugging -> '
          'Load Temporary Add-on)')
    return 0


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------


def _report_command(args: argparse.Namespace) -> int:
    root = _root(args)
    logger = _logger(args)
    source = Path(args.src)
    if not source.is_absolute():
        source = root / source
    assets = Path(args.assets)
    if not assets.is_absolute():
        assets = root / assets
    try:
        analyzer = ExtensionAnalyzer(PortBuilder(logger=logger))
        report = analyzer.analyze(source, assets)
    except SihFirefoxError as error:
        logger.error(str(error))
        return 2

    print(report.render())
    _write_json(args.json, report.to_dict())
    return 0 if report.ok else 1


# ---------------------------------------------------------------------------
# fetch
# ---------------------------------------------------------------------------


def _analyze_directory(
    source_dir: Path,
    assets_dir: Path,
    logger: BuildLogger,
) -> CompatibilityReport:
    analyzer = ExtensionAnalyzer(PortBuilder(logger=logger))
    return analyzer.analyze(source_dir, assets_dir)


def _port_directory(
    root: Path,
    source_dir: Path,
    assets_dir: Path,
    logger: BuildLogger,
    *,
    keep_build: bool,
    destination: Path | None = None,
) -> tuple[CompatibilityReport, dict[str, Any] | None, str | None]:
    """Analyse a source tree and optionally keep the generated package."""
    if not keep_build:
        report = _analyze_directory(source_dir, assets_dir, logger)
        return report, None, None

    output = destination or (source_dir.parent / 'firefox-ext')
    paths = PackagePaths.create(
        root=root,
        source_dir=source_dir,
        output_dir=output,
        assets_dir=assets_dir,
    )
    builder = PortBuilder(logger=logger)
    result = builder.build(paths)
    profile = builder.registry.profile_for(result.version)
    report = build_report(result, profile.name if profile else None)
    return report, _build_summary(result), _relative(root, output)


def _fetch_one(
    target: str,
    version: str | None,
    *,
    root: Path,
    args: argparse.Namespace,
    logger: BuildLogger,
) -> VersionRecord:
    target_path = Path(target)
    local_crx = target_path if target_path.is_file() else None
    if local_crx is not None:
        # Trust the archive, not the file name: a manually downloaded CRX often
        # carries a mirror suffix and the id must still be checked by the parser.
        hint = CrxArchive.from_path(local_crx)
        extension_id = hint.extension_id or CHROME_EXTENSION_ID
    else:
        extension_id = detect_extension_id(target)
    request = CrxRequest(
        extension_id,
        ExtensionVersion.parse(version) if version else None,
    )
    dest = Path(args.dest)
    if not dest.is_absolute():
        dest = root / dest
    catalog = HistoryCatalog(_catalog_path(root, args))

    if local_crx is not None:
        downloader = ExtensionDownloader(
            sources=[LocalFileSource(local_crx)], cache_dir=dest, logger=logger)
    else:
        downloader = ExtensionDownloader(cache_dir=dest, logger=logger)
    downloaded = downloader.fetch(request, force=args.force or local_crx is not None)
    archive = downloaded.archive
    detected = archive.version

    extract_dir = root / 'versions' / str(detected) / 'chrome-src'
    count = archive.extract(extract_dir)
    logger.info(f'[crx] extracted {count} files to {_relative(root, extract_dir)}')

    prefix = extract_extension_id(target)
    if prefix and archive.extension_id and prefix != archive.extension_id:
        logger.warn(
            f'[crx] the link names {prefix} but the archive is signed by '
            f'{archive.extension_id}')

    record = VersionRecord(
        version=str(detected),
        status=STATUS_PORTED,
        extension_id=archive.extension_id or extension_id,
        sha256=downloaded.sha256,
        size=downloaded.size,
        source=downloaded.source,
        url=downloaded.url,
        downloaded_at=utc_now(),
        crx_path=_cache_reference(root, dest, archive),
        source_dir=_relative(root, extract_dir),
    )

    report, build, output_dir = _port_directory(
        root, extract_dir, _assets(root, args), logger,
        keep_build=args.keep_build,
    )
    record.analysis = report.to_dict()
    record.status = STATUS_PORTED if report.ok else STATUS_FAILED
    if build is not None:
        record.build = build
        record.output_dir = output_dir

    catalog.upsert(record)
    print(report.render())
    return record


def _cache_reference(root: Path, dest: Path, archive: CrxArchive) -> str | None:
    name = f'{archive.extension_id or "unknown"}-{archive.version}.crx'
    path = dest / name
    return _relative(root, path) if path.is_file() else None


def _catalog_path(root: Path, args: argparse.Namespace) -> Path:
    path = Path(args.catalog)
    return path if path.is_absolute() else root / path


def _assets(root: Path, args: argparse.Namespace) -> Path:
    path = Path(args.assets)
    return path if path.is_absolute() else root / path


def _fetch_command(args: argparse.Namespace) -> int:
    root = _root(args)
    logger = _logger(args)
    try:
        record = _fetch_one(args.target, args.version, root=root, args=args,
                            logger=logger)
    except VersionUnavailableError as error:
        logger.error(str(error))
        _record_terminal(root, args, logger, args.version, STATUS_UNAVAILABLE,
                         str(error))
        return 2
    except DownloadError as error:
        logger.error(str(error))
        _record_terminal(root, args, logger, args.version, STATUS_FAILED,
                         str(error))
        return 1
    except SihFirefoxError as error:
        logger.error(str(error))
        return 1
    return 0 if record.status == STATUS_PORTED else 1


def _record_terminal(
    root: Path,
    args: argparse.Namespace,
    logger: BuildLogger,
    version: str | None,
    status: str,
    reason: str,
) -> None:
    if not version:
        return
    catalog = HistoryCatalog(_catalog_path(root, args))
    record = VersionRecord(
        version=str(ExtensionVersion.parse(version)),
        status=status,
        source=None,
    )
    record.add_note(reason)
    catalog.upsert(record)
    logger.info(f'[catalog] v{version} recorded as {status}')


# ---------------------------------------------------------------------------
# versions
# ---------------------------------------------------------------------------


def _local_source_version(root: Path) -> str | None:
    """Version of the local ``chrome-src/``, or None when there is no source.

    The newest version in the catalog is ported straight from the checkout
    instead of a fresh download, so the check must follow the checkout rather
    than a hard-coded release number.
    """
    manifest = root / 'chrome-src' / 'manifest.json'
    if not manifest.is_file():
        return None
    try:
        return str(ExtensionVersion.parse(
            json.loads(manifest.read_text(encoding='utf-8'))['version']))
    except (SihFirefoxError, KeyError, ValueError):
        return None


def _local_record(
    root: Path,
    assets_dir: Path,
    logger: BuildLogger,
    *,
    keep_build: bool,
) -> VersionRecord:
    source = root / 'chrome-src'
    if not (source / 'manifest.json').is_file():
        raise SihFirefoxError(f'local Chrome source is missing: {source}')
    version = ExtensionVersion.parse(
        json.loads((source / 'manifest.json').read_text(encoding='utf-8'))['version'])

    record = VersionRecord(
        version=str(version),
        status=STATUS_PORTED,
        source='local chrome-src',
        source_dir=_relative(root, source),
    )
    for candidate in (root / 'downloads' / f'{CHROME_EXTENSION_ID}-{version}.crx',
                      root / 'downloads' / f'steam-inventory-helper-{version}.crx'):
        if not candidate.is_file():
            continue
        try:
            archive = CrxArchive.from_path(candidate)
            archive.verify()
        except SihFirefoxError as error:
            record.add_note(f'local CRX {candidate.name} is unusable: {error}')
            continue
        record.sha256 = archive.sha256
        record.size = archive.size
        record.downloaded_at = utc_now()
        record.crx_path = _relative(root, candidate)
        record.url = str(candidate)
        break
    else:
        record.add_note('no local CRX was found; sha256 and size are unknown')

    report, build, output_dir = _port_directory(
        root, source, assets_dir, logger, keep_build=keep_build)
    record.analysis = report.to_dict()
    record.status = STATUS_PORTED if report.ok else STATUS_FAILED
    if build is not None:
        record.build = build
        record.output_dir = output_dir
    return record


def _versions_command(args: argparse.Namespace) -> int:
    root = _root(args)
    logger = _logger(args)
    assets = _assets(root, args)
    catalog = HistoryCatalog(_catalog_path(root, args))
    requested = [item.strip() for item in (args.only or '').split(',') if item.strip()]
    versions = requested or list(KNOWN_VERSIONS)
    existing = {record.version: record for record in catalog.load()}
    failures = 0

    for version in versions:
        previous = existing.get(version)
        if args.skip_existing and previous and previous.status in (
                STATUS_PORTED, STATUS_FAILED, STATUS_UNAVAILABLE):
            print(f'[skip] v{version}: already recorded as {previous.status}')
            continue
        print(f'\n=== SIH {version}')
        try:
            if version == _local_source_version(root):
                record = _local_record(root, assets, logger,
                                       keep_build=args.keep_build)
            else:
                record = _fetch_one(CHROME_EXTENSION_ID, version, root=root,
                                    args=args, logger=logger)
        except VersionUnavailableError as error:
            logger.warn(f'[catalog] v{version}: {error}')
            record = VersionRecord(version=version, status=STATUS_UNAVAILABLE)
            record.add_note(str(error))
        except DownloadError as error:
            logger.error(f'[catalog] v{version}: {error}')
            record = VersionRecord(version=version, status=STATUS_FAILED)
            record.add_note(f'download failed: {error}')
        except SihFirefoxError as error:
            logger.error(f'[catalog] v{version}: {error}')
            record = VersionRecord(version=version, status=STATUS_FAILED,
                                   downloaded_at=utc_now())
            record.add_note(str(error))
        catalog.upsert(record)
        if record.status != STATUS_PORTED:
            failures += 1
        print(f'[{record.status}] v{version}')

    print('\n[catalog] ' + _relative(root, catalog.path))
    for record in catalog.load():
        print(f'  {record.version:<8} {record.status:<12} '
              f'{record.sha256[:16] if record.sha256 else "-"}')
    return 0 if failures == 0 else 1


# ---------------------------------------------------------------------------
# argument parsing
# ---------------------------------------------------------------------------


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--assets', default='firefox-assets',
                        help='Firefox shim directory (default: firefox-assets)')
    parser.add_argument('--root', default=None,
                        help='project root (default: the directory with port.py)')
    parser.add_argument('--verbose', action='store_true', help='log every patch')


def _add_catalog(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--catalog', default='versions/history.json',
                        help='version catalog path (default: versions/history.json)')


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='sih-firefox',
        description='Build the Firefox port of Steam Inventory Helper.')
    subparsers = parser.add_subparsers(dest='command')

    build = subparsers.add_parser('build', help='port a Chrome package')
    build.add_argument('--src', default='chrome-src', help='Chrome package directory')
    build.add_argument('--out', default='firefox-ext', help='output directory')
    build.add_argument('--json', default=None, help='write the build result as JSON')
    _add_common(build)

    report = subparsers.add_parser('report', help='compatibility report, no output tree')
    report.add_argument('--src', default='chrome-src', help='Chrome package directory')
    report.add_argument('--json', default=None, help='write the report as JSON')
    _add_common(report)

    fetch = subparsers.add_parser('fetch', help='download, extract and analyse a CRX')
    fetch.add_argument('target', help='Web Store link, extension id or CRX URL')
    fetch.add_argument('--version', default=None, help='exact version to fetch')
    fetch.add_argument('--dest', default='downloads', help='CRX cache directory')
    fetch.add_argument('--keep-build', action='store_true',
                       help='keep the ported package under versions/<version>/')
    fetch.add_argument('--force', action='store_true', help='ignore the cache')
    _add_common(fetch)
    _add_catalog(fetch)

    versions = subparsers.add_parser('versions', help='sweep the known SIH versions')
    versions.add_argument('--only', default=None,
                          help='comma-separated versions (default: the known list)')
    versions.add_argument('--dest', default='downloads', help='CRX cache directory')
    versions.add_argument('--keep-build', action='store_true',
                          help='keep each ported package under versions/<version>/')
    versions.add_argument('--skip-existing', action='store_true',
                          help='do not re-run versions already in the catalog')
    versions.add_argument('--force', action='store_true', help='ignore cached CRX files')
    _add_common(versions)
    _add_catalog(versions)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] not in COMMANDS and arguments[0] not in (
            '-h', '--help'):
        arguments.insert(0, 'build')

    parser = build_parser()
    args = parser.parse_args(arguments)
    if not args.command:
        args = parser.parse_args(['build', *arguments]) if arguments else \
            parser.parse_args(['build'])

    handlers = {
        'build': _build_command,
        'report': _report_command,
        'fetch': _fetch_command,
        'versions': _versions_command,
    }
    return handlers[args.command](args)


if __name__ == '__main__':
    sys.exit(main())
