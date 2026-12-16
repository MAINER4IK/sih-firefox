"""Patch package: primitives, concrete patches, registry and engine."""

from __future__ import annotations

from .base import FilePatch, Patch, PatchContext, PatchOutcome, PatchStage, RegexFilePatch
from .engine import PatchEngine, PatchRun
from .registry import (
    LEGACY_PROFILE,
    MODERN_PROFILE,
    PatchRegistry,
    VersionProfile,
    build_default_registry,
)

__all__ = [
    'FilePatch',
    'Patch',
    'PatchContext',
    'PatchEngine',
    'PatchOutcome',
    'PatchRegistry',
    'PatchRun',
    'PatchStage',
    'RegexFilePatch',
    'VersionProfile',
    'LEGACY_PROFILE',
    'MODERN_PROFILE',
    'build_default_registry',
]
