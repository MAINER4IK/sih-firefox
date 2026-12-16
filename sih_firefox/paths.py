"""Filesystem layout of a build."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .constants import FIREFOX_DIR

DEFAULT_SOURCE_DIR = 'chrome-src'
DEFAULT_OUTPUT_DIR = 'firefox-ext'
DEFAULT_ASSETS_DIR = 'firefox-assets'


@dataclass(frozen=True)
class PackagePaths:
    """Absolute paths used by one build (no module-level globals)."""

    root: Path
    source_dir: Path
    output_dir: Path
    assets_dir: Path
    firefox_dir: str = FIREFOX_DIR

    @classmethod
    def create(
        cls,
        root: str | Path,
        source_dir: str | Path = DEFAULT_SOURCE_DIR,
        output_dir: str | Path = DEFAULT_OUTPUT_DIR,
        assets_dir: str | Path = DEFAULT_ASSETS_DIR,
    ) -> 'PackagePaths':
        root_path = Path(root).resolve()
        source = Path(source_dir)
        output = Path(output_dir)
        assets = Path(assets_dir)
        return cls(
            root=root_path,
            source_dir=(root_path / source).resolve() if not source.is_absolute() else source,
            output_dir=(root_path / output).resolve() if not output.is_absolute() else output,
            assets_dir=(root_path / assets).resolve() if not assets.is_absolute() else assets,
            firefox_dir=FIREFOX_DIR,
        )

    @property
    def source_manifest(self) -> Path:
        return self.source_dir / 'manifest.json'

    @property
    def output_manifest(self) -> Path:
        return self.output_dir / 'manifest.json'

    @property
    def shim_dir(self) -> Path:
        return self.output_dir / self.firefox_dir

    def shim(self, name: str) -> Path:
        return self.assets_dir / name
