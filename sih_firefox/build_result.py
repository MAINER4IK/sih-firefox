"""Result of one port build.

``BuildResult`` is the value the CLI prints, the tests assert on and the version
catalog stores.  It is deliberately a plain data object: the builder owns the
process, the result owns the facts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from .patching.engine import PatchRun
from .version import ExtensionVersion


@dataclass(frozen=True)
class PackageStats:
    """What the built package looks like on disk."""

    files: int
    bytes: int
    shims: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {'files': self.files, 'bytes': self.bytes, 'shims': list(self.shims)}


@dataclass(frozen=True)
class BuildResult:
    """Facts about a completed (possibly failed) build."""

    version: ExtensionVersion
    source_dir: Path
    output_dir: Path
    manifest: Mapping[str, Any]
    patches: PatchRun
    stats: PackageStats | None
    leftovers: tuple[tuple[str, int], ...]
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        return {
            'version': str(self.version),
            'source_dir': str(self.source_dir),
            'output_dir': str(self.output_dir),
            'ok': self.ok,
            'files': self.stats.files if self.stats else 0,
            'bytes': self.stats.bytes if self.stats else 0,
            'patches': {
                outcome.patch_id: {
                    'matches': outcome.matches,
                    'files': len(outcome.changed_files),
                    'detail': outcome.detail,
                }
                for outcome in self.patches.outcomes
            },
            'leftovers': {name: count for name, count in self.leftovers},
            'errors': list(self.errors),
            'warnings': list(self.warnings),
            'seconds': round(self.seconds, 3),
        }
