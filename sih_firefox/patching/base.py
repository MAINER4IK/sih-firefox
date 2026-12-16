"""Patch primitives: context, outcome, stage and the ``Patch`` contract."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path
from typing import Iterator, Mapping, Sequence, Any

from ..log import BuildLogger
from ..paths import PackagePaths
from ..version import ExtensionVersion


class PatchStage(IntEnum):
    """Deterministic execution order.

    JavaScript transforms run first and in the order they are registered: the
    prelude is inserted last, after every URL helper rewrite, exactly like the
    original monolithic builder.
    """

    JAVASCRIPT = 10
    ASSETS = 20
    DIAGNOSTICS = 30
    SOURCEMAPS = 40
    CSS = 50
    HTML = 60


@dataclass
class PatchOutcome:
    patch_id: str
    matches: int = 0
    changed_files: list[str] = field(default_factory=list)
    detail: str = ''

    @property
    def applied(self) -> bool:
        return self.matches > 0 or bool(self.changed_files)


@dataclass
class PatchContext:
    """Everything a patch may touch, injected explicitly.

    File contents are cached as raw bytes for the lifetime of one build: the
    patches run in several passes over the same tree, and on Windows reading
    every bundle again per pass dominated the build time.  Caching bytes (not
    decoded text) keeps strict and lossy reads correct, and writes update the
    cache so later passes see earlier patches.
    """

    paths: PackagePaths
    logger: BuildLogger
    source_manifest: Mapping[str, Any]
    version: ExtensionVersion
    prelude: str
    _files: tuple[Path, ...] | None = field(default=None, init=False, repr=False, compare=False)
    _raw: dict[Path, bytes] = field(default_factory=dict, init=False, repr=False, compare=False)

    def rel(self, path: Path) -> str:
        return path.relative_to(self.paths.output_dir).as_posix()

    def _all_files(self) -> tuple[Path, ...]:
        if self._files is None:
            root = self.paths.output_dir
            self._files = tuple(sorted(path for path in root.rglob('*') if path.is_file()))
        return self._files

    def iter_files(
        self,
        suffixes: Sequence[str],
        skip_top_level: Sequence[str] = (),
    ) -> Iterator[Path]:
        suffixes = tuple(suffixes)
        skip = set(skip_top_level)
        root = self.paths.output_dir
        for path in self._all_files():
            if not path.name.endswith(suffixes):
                continue
            if skip:
                relative = path.relative_to(root).as_posix()
                if relative.split('/', 1)[0] in skip:
                    continue
            yield path

    def _read_bytes(self, path: Path) -> bytes:
        cached = self._raw.get(path)
        if cached is None:
            cached = path.read_bytes()
            self._raw[path] = cached
        return cached

    def read_text(self, path: Path) -> str:
        return self._read_bytes(path).decode('utf-8')

    def read_text_lossy(self, path: Path) -> str:
        return self._read_bytes(path).decode('utf-8', errors='replace')

    def write_text(self, path: Path, text: str) -> None:
        data = text.encode('utf-8')
        path.write_bytes(data)
        self._raw[path] = data


class Patch(ABC):
    """One named transformation with an explicit applicability rule."""

    id: str
    description: str
    stage: PatchStage
    required: bool = True

    def applies_to(self, version: ExtensionVersion) -> bool:
        return True

    @abstractmethod
    def apply(self, context: PatchContext) -> PatchOutcome:
        raise NotImplementedError

    def __repr__(self) -> str:
        return f'<{type(self).__name__} {self.id}>'


class FilePatch(Patch):
    """Patch that rewrites files matching suffixes.

    Subclasses implement ``transform``; the base class takes care of reading,
    writing only changed files and collecting statistics.
    """

    suffixes: Sequence[str] = ('.js',)
    skip_top_level: Sequence[str] = ()

    @abstractmethod
    def transform(self, text: str, relative: str, context: PatchContext) -> tuple[str, int]:
        """Return (new text, number of replacements)."""
        raise NotImplementedError

    def apply(self, context: PatchContext) -> PatchOutcome:
        outcome = PatchOutcome(self.id)
        for path in context.iter_files(self.suffixes, self.skip_top_level):
            relative = context.rel(path)
            original = context.read_text(path)
            text, count = self.transform(original, relative, context)
            if count:
                outcome.matches += count
            if text != original:
                context.write_text(path, text)
                outcome.changed_files.append(relative)
        return outcome


class RegexFilePatch(FilePatch):
    """A FilePatch driven by an ordered list of (pattern, replacement)."""

    replacements: Sequence[tuple[re.Pattern[str], str]] = ()

    def transform(self, text: str, relative: str, context: PatchContext) -> tuple[str, int]:
        count = 0
        for pattern, replacement in self.replacements:
            text, hits = pattern.subn(replacement, text)
            count += hits
        return text, count
