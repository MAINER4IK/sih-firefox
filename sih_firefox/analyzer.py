"""Compatibility report for an arbitrary SIH package.

The report answers one question: *does this version port, and which patches
found their targets?*  It is produced by running the real build into a
throw-away directory, so the numbers cannot drift from the build behaviour, and
the source tree is never modified.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .build_result import BuildResult
from .builder import PortBuilder
from .constants import CHROME_ONLY_API_MARKERS
from .log import BuildLogger, silent_logger
from .manifest import ManifestBuilder, load_manifest
from .patching.registry import build_default_registry
from .paths import PackagePaths
from .version import ExtensionVersion

_APPLIED = 'applied'
_OPTIONAL = 'optional-missing'
_MISSING = 'missing'
_FAILED = 'failed'


@dataclass(frozen=True)
class PatchReport:
    id: str
    description: str
    stage: int
    required: bool
    matches: int
    files: int
    detail: str
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            'id': self.id,
            'description': self.description,
            'stage': self.stage,
            'required': self.required,
            'matches': self.matches,
            'files': self.files,
            'detail': self.detail,
            'status': self.status,
        }


@dataclass(frozen=True)
class CompatibilityReport:
    version: ExtensionVersion
    profile: str | None
    ok: bool
    source_files: int
    source_bytes: int
    manifest_version: Any
    permissions: tuple[str, ...]
    patches: tuple[PatchReport, ...]
    chrome_only: tuple[tuple[str, int], ...]
    shims: tuple[str, ...]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            'version': str(self.version),
            'profile': self.profile,
            'ok': self.ok,
            'source_files': self.source_files,
            'source_bytes': self.source_bytes,
            'manifest_version': self.manifest_version,
            'permissions': list(self.permissions),
            'patches': [patch.to_dict() for patch in self.patches],
            'chrome_only': {name: count for name, count in self.chrome_only},
            'shims': list(self.shims),
            'errors': list(self.errors),
            'warnings': list(self.warnings),
        }

    def render(self) -> str:
        state = 'OK' if self.ok else 'FAILED'
        lines = [
            f'compatibility: SIH {self.version} [{state}]',
            f'  profile: {self.profile or "none"}',
            f'  source: {self.source_files} files, {self.source_bytes} bytes, '
            f'manifest_version={self.manifest_version!r}',
            f'  shims: {", ".join(self.shims) or "none"}',
            '  patches:',
        ]
        for patch in self.patches:
            flag = '!' if patch.status in (_MISSING, _FAILED) else ' '
            lines.append(
                f'   {flag} {patch.id:<32} {patch.status:<16} '
                f'{patch.matches:>5} match(es) in {patch.files} file(s)')
        if self.chrome_only:
            lines.append('  chrome-only APIs still referenced after the build:')
            for name, count in self.chrome_only:
                lines.append(f'    - {name} x{count}')
        if self.errors:
            lines.append('  errors:')
            lines.extend('    - ' + error for error in self.errors)
        if self.warnings:
            lines.append('  warnings:')
            lines.extend('    - ' + warning for warning in self.warnings)
        return '\n'.join(lines)


class ExtensionAnalyzer:
    """Runs the build into a temporary directory and summarises the outcome."""

    def __init__(self, builder: PortBuilder | None = None) -> None:
        self.builder = builder

    def analyze(
        self,
        source_dir: str | Path,
        assets_dir: str | Path,
        logger: BuildLogger | None = None,
    ) -> CompatibilityReport:
        source = Path(source_dir).resolve()
        assets = Path(assets_dir).resolve()
        if not source.is_dir():
            raise FileNotFoundError(f'source directory does not exist: {source}')

        manifest = load_manifest(source / 'manifest.json')
        probe_logger = logger or silent_logger()
        builder = self.builder or PortBuilder(
            manifest_builder=ManifestBuilder(), logger=probe_logger)

        with tempfile.TemporaryDirectory(prefix='sih-analyze-') as temporary:
            output = Path(temporary)
            paths = PackagePaths.create(
                root=source.parent,
                source_dir=source,
                output_dir=output,
                assets_dir=assets,
            )
            result = builder.build(paths)
            report = build_report(result, self._registry_profile(result))
        return report

    # -- helpers ------------------------------------------------------------

    def _registry_profile(self, result: BuildResult) -> str | None:
        registry = self.builder.registry if self.builder else build_default_registry()
        profile = registry.profile_for(result.version)
        return profile.name if profile else None


def build_report(result: BuildResult, profile: str | None = None) -> CompatibilityReport:
    """Turn a finished build into a compatibility report."""
    registry = build_default_registry()
    failed = {error for error in result.errors}
    patches: list[PatchReport] = []
    for patch in sorted(registry.select(result.version), key=lambda item: item.stage):
        outcome = result.patches.outcome(patch.id)
        required = registry.required_in(patch, result.version)
        if outcome is None:
            status = _FAILED
            matches = files = 0
            detail = next(
                (error for error in failed if patch.id in error), 'patch did not run')
        else:
            matches = outcome.matches
            files = len(outcome.changed_files)
            detail = outcome.detail
            if matches:
                status = _APPLIED
            elif required:
                status = _MISSING
            else:
                status = _OPTIONAL
        patches.append(PatchReport(
            id=patch.id,
            description=patch.description,
            stage=patch.stage,
            required=required,
            matches=matches,
            files=files,
            detail=detail,
            status=status,
        ))

    source_files, source_bytes = _measure(result.source_dir)
    chrome_only = _scan_markers(result.output_dir, CHROME_ONLY_API_MARKERS)

    return CompatibilityReport(
        version=result.version,
        profile=profile,
        ok=result.ok,
        source_files=source_files,
        source_bytes=source_bytes,
        manifest_version=result.manifest.get('manifest_version'),
        permissions=tuple(result.manifest.get('permissions', ())),
        patches=tuple(patches),
        chrome_only=chrome_only,
        shims=result.stats.shims if result.stats else (),
        errors=result.errors,
        warnings=result.warnings,
    )


def _measure(root: Path) -> tuple[int, int]:
    files = 0
    size = 0
    for path in root.rglob('*'):
        if path.is_file():
            files += 1
            size += path.stat().st_size
    return files, size


def _scan_markers(root: Path, markers: tuple[str, ...]) -> tuple[tuple[str, int], ...]:
    counts = {marker: 0 for marker in markers}
    for path in root.rglob('*.js'):
        text = path.read_text(encoding='utf-8', errors='replace')
        for marker in markers:
            hits = text.count(marker)
            if hits:
                counts[marker] += hits
    return tuple((marker, count) for marker, count in counts.items() if count)
