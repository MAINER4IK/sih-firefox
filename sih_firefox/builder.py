"""The build itself: copy, patch, manifest, post-build invariants.

The builder is the only component that mutates the output tree.  Everything it
needs is injected, so a test can build into a temporary directory with a silent
logger and a stub registry.
"""

from __future__ import annotations

import os
import re
import shutil
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

from .build_result import BuildResult, PackageStats
from .constants import (
    ALLOWED_CHROME_URL_LEFTOVERS,
    BACKGROUND_BUNDLES,
    SHIM_FILES,
    SKIP_ROOT,
    THIRD_PARTY_EXTENSION_URLS,
)
from .errors import PackageError
from .log import BuildLogger, silent_logger
from .manifest import ManifestBuilder, load_manifest
from .patching.base import PatchContext
from .patching.engine import PatchEngine
from .patching.registry import PatchRegistry, build_default_registry
from .paths import PackagePaths
from .version import ExtensionVersion


def detect_background_scripts(
    source_dir: Path,
    manifest: Mapping[str, Any],
) -> tuple[str, ...]:
    """Scripts the Chrome background page loads, in their original order.

    The service worker is the authoritative list: newer builds import an Angular
    background bundle, older ones do not.  A fixed list made every pre-Angular
    package fail the required-file check and would have produced a Firefox
    manifest pointing at a file that does not exist.
    """
    worker = source_dir / 'service-worker.js'
    if worker.is_file():
        text = worker.read_text(encoding='utf-8', errors='replace')
        match = re.search(r'importScripts\s*\(([^)]*)\)', text)
        if match:
            scripts = [name for name in re.findall(r'''["']([^"']+)["']''', match.group(1))
                       if not name.startswith(('http://', 'https://', '//'))]
            scripts = [name[2:] if name.startswith('./') else name for name in scripts]
            if scripts:
                return tuple(dict.fromkeys(scripts))

    background = manifest.get('background')
    if isinstance(background, Mapping):
        scripts = background.get('scripts')
        if isinstance(scripts, Sequence) and scripts:
            return tuple(str(name) for name in scripts)

    return tuple(name for name in BACKGROUND_BUNDLES if (source_dir / name).is_file())


class PortBuilder:
    """Builds ``<output>`` from an unpacked Chrome package."""

    def __init__(
        self,
        registry: PatchRegistry | None = None,
        manifest_builder: ManifestBuilder | None = None,
        logger: BuildLogger | None = None,
    ) -> None:
        self.registry = registry or build_default_registry()
        self.manifest_builder = manifest_builder or ManifestBuilder()
        self.logger = logger or silent_logger()

    # -- public API ---------------------------------------------------------

    def build(
        self,
        paths: PackagePaths,
        version: ExtensionVersion | None = None,
    ) -> BuildResult:
        started = time.perf_counter()

        if not paths.source_dir.is_dir():
            raise PackageError(f'source directory does not exist: {paths.source_dir}')

        source_manifest = load_manifest(paths.source_manifest)
        detected = ExtensionVersion.parse(source_manifest.get('version', '0'))
        is_mv2 = source_manifest.get('manifest_version') == 2
        background_scripts = detect_background_scripts(paths.source_dir, source_manifest)
        if not is_mv2 and 'bundle/js/common.js' not in background_scripts:
            background_scripts = ('bundle/js/common.js', *background_scripts)
        shim_files = ('compat.js',) if is_mv2 else SHIM_FILES
        if version is not None and version != detected:
            self.logger.warn(
                f'manifest version {detected} differs from the requested {version}')

        self._copy_tree(paths, shim_files)

        prelude = (paths.assets_dir / 'prelude.js').read_text(encoding='utf-8')
        context = PatchContext(
            paths=paths,
            logger=self.logger,
            source_manifest=source_manifest,
            version=detected,
            prelude=prelude,
        )

        run = PatchEngine(self.registry, self.logger).run(context)
        self.logger.info(
            '[patch] {} patch(es) applied, {} match(es)'.format(
                sum(1 for outcome in run.outcomes if outcome.applied),
                run.matches,
            ))

        manifest = self.manifest_builder.write(
            source_manifest, paths.output_manifest,
            background_scripts=background_scripts)
        self.logger.info(
            '[manifest] written: {} content script entries, permissions {}'.format(
                len(manifest['content_scripts']),
                ', '.join(manifest['permissions']),
            ))

        required_files = (
            'manifest.json',
            *[f'{paths.firefox_dir}/{name}' for name in shim_files],
            *(('bundle/js/common.js',) if not is_mv2 else ()),
            *background_scripts,
        )
        check_errors, leftovers = self._check_package(
            paths, context, required_files)
        stats = self._collect_stats(paths)

        errors = tuple(dict.fromkeys([*run.errors, *check_errors]))
        return BuildResult(
            version=detected,
            source_dir=paths.source_dir,
            output_dir=paths.output_dir,
            manifest=manifest,
            patches=run,
            stats=stats,
            leftovers=leftovers,
            errors=errors,
            warnings=tuple(self.logger.warnings),
            seconds=time.perf_counter() - started,
        )

    # -- steps --------------------------------------------------------------

    def _copy_tree(self, paths: PackagePaths, shim_files: Sequence[str]) -> None:
        if paths.output_dir.exists():
            shutil.rmtree(paths.output_dir)
        paths.output_dir.mkdir(parents=True)

        for entry in sorted(os.listdir(paths.source_dir)):
            if entry in SKIP_ROOT:
                continue
            source = paths.source_dir / entry
            destination = paths.output_dir / entry
            if source.is_dir():
                shutil.copytree(source, destination)
            else:
                shutil.copy2(source, destination)

        missing = [name for name in shim_files if not (paths.assets_dir / name).is_file()]
        if missing:
            raise PackageError(
                'Firefox shim(s) missing from {}: {}'.format(
                    paths.assets_dir, ', '.join(missing)))

        shim_dir = paths.shim_dir
        shim_dir.mkdir(parents=True, exist_ok=True)
        for name in shim_files:
            shutil.copy2(paths.assets_dir / name, shim_dir / name)
        self.logger.info(f'[copy] package tree written to {paths.output_dir.name}/')

    def _check_package(
        self,
        paths: PackagePaths,
        context: PatchContext,
        required_files: Sequence[str],
    ) -> tuple[list[str], tuple[tuple[str, int], ...]]:
        errors: list[str] = []
        for relative in required_files:
            if not (paths.output_dir / relative).exists():
                message = f'required package file is missing: {relative}'
                errors.append(message)
                self.logger.error(message)

        leftovers: list[tuple[str, int]] = []
        unexpected: list[tuple[str, int]] = []
        for path in context.iter_files(('.js', '.css', '.html')):
            text = context.read_text_lossy(path)
            if 'chrome-extension://' not in text:
                continue
            relative = path.relative_to(paths.output_dir).as_posix()
            hits = text.count('chrome-extension://')
            leftovers.append((relative, hits))
            package_hits = hits
            for url in THIRD_PARTY_EXTENSION_URLS:
                package_hits -= text.count(url)
            if package_hits > 0 and relative not in ALLOWED_CHROME_URL_LEFTOVERS:
                unexpected.append((relative, package_hits))

        if unexpected:
            message = 'chrome-extension:// still present in: ' + ', '.join(
                f'{name} x{hits}' for name, hits in unexpected)
            errors.append(message)
            self.logger.error(message)

        if leftovers:
            self.logger.info(
                '[check] expected chrome-extension:// references kept: ' + ', '.join(
                    f'{name} x{hits}' for name, hits in leftovers))
        else:
            self.logger.info('[check] no chrome-extension:// references left')
        return errors, tuple(leftovers)

    def _collect_stats(self, paths: PackagePaths) -> PackageStats:
        files = 0
        size = 0
        for path in paths.output_dir.rglob('*'):
            if path.is_file():
                files += 1
                size += path.stat().st_size
        shims = tuple(sorted(path.name for path in paths.shim_dir.glob('*.js')))
        return PackageStats(files=files, bytes=size, shims=shims)


def build_default(paths: PackagePaths, logger: BuildLogger | None = None) -> BuildResult:
    """Convenience wrapper for scripts and tests."""
    return PortBuilder(logger=logger).build(paths)


def ensure_assets(assets_dir: Path) -> None:
    """Fail early when the shim directory was not checked out next to the code."""
    if not assets_dir.is_dir():
        raise PackageError(f'Firefox asset directory does not exist: {assets_dir}')
