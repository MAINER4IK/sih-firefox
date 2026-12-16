"""Patch registry and version profiles."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable, Sequence

from ..version import ExtensionVersion
from .base import Patch


@dataclass(frozen=True)
class VersionProfile:
    """Rules for one generation of SIH.

    ``optional_patches`` relaxes patches that are enhancements rather than
    requirements for that generation (for example, the SDA import dialog did
    not exist before 2.15).  A required patch that finds no target still fails
    the build, which is the guard against silently shipping a broken port.
    """

    name: str
    description: str
    applies: Callable[[ExtensionVersion], bool]
    optional_patches: frozenset[str] = frozenset()


MODERN_PROFILE = VersionProfile(
    name='modern',
    description='SIH 2.15.x layout (current reference source)',
    applies=lambda version: version.at_least('2.15.0'),
)

LEGACY_PROFILE = VersionProfile(
    name='legacy',
    description='SIH 2.9-2.14 layout; enhancement-only patches may be absent',
    applies=lambda version: version.below('2.15.0'),
    optional_patches=frozenset({
        'assets.fetch-through-background',
        'sda.import-diagnostics',
    }),
)

# 1.x is Manifest V2 and uses the old extension API: URLs come from
# chrome.extension.getURL (Firefox serves them natively), messaging passes no
# extension id and there is no page-world bundle.  Those patches have no target
# by design; the MV2 manifest and background list are handled by the builder.
MV2_PROFILE = VersionProfile(
    name='mv2',
    description='SIH 1.x layout, Manifest V2 with the legacy extension APIs',
    applies=lambda version: version.below('2.0.0'),
    optional_patches=frozenset({
        'js.extension-urls',
        'js.messaging-id',
        'js.sihid-injection',
        'js.background-hooks',
        'assets.fetch-through-background',
        'sda.import-diagnostics',
        'css.extension-urls',
        'html.compat-shim',
    }),
)


@dataclass
class PatchRegistry:
    """Ordered collection of patches plus the profiles that relax them."""

    patches: list[Patch] = field(default_factory=list)
    profiles: list[VersionProfile] = field(
        default_factory=lambda: [MODERN_PROFILE, MV2_PROFILE, LEGACY_PROFILE])

    def register(self, patch: Patch) -> 'PatchRegistry':
        if any(existing.id == patch.id for existing in self.patches):
            raise ValueError(f'duplicate patch id: {patch.id}')
        self.patches.append(patch)
        return self

    def profile_for(self, version: ExtensionVersion) -> VersionProfile | None:
        for profile in self.profiles:
            if profile.applies(version):
                return profile
        return None

    def select(self, version: ExtensionVersion) -> list[Patch]:
        return [patch for patch in self.patches if patch.applies_to(version)]

    def required_in(self, patch: Patch, version: ExtensionVersion) -> bool:
        if not patch.required:
            return False
        profile = self.profile_for(version)
        if profile and patch.id in profile.optional_patches:
            return False
        return True

    def ids(self) -> Sequence[str]:
        return [patch.id for patch in self.patches]


def build_default_registry() -> PatchRegistry:
    """The complete patch set of the 2.15 line, in execution order."""
    from .js import (
        BackgroundHooksPatch,
        ExtensionUrlPatch,
        GetUrlPatch,
        MessagingIdPatch,
        PreludePatch,
        SihIdInjectionPatch,
        SihIdValidatorPatch,
    )
    from .web import (
        AssetFetchPatch,
        CssExtensionUrlPatch,
        HtmlCompatShimPatch,
        SdaDiagnosticsPatch,
        SourceMapPatch,
    )

    registry = PatchRegistry()
    for patch in (
        ExtensionUrlPatch(),
        GetUrlPatch(),
        MessagingIdPatch(),
        SihIdValidatorPatch(),
        SihIdInjectionPatch(),
        BackgroundHooksPatch(),
        PreludePatch(),
        AssetFetchPatch(),
        SdaDiagnosticsPatch(),
        SourceMapPatch(),
        CssExtensionUrlPatch(),
        HtmlCompatShimPatch(),
    ):
        registry.register(patch)
    return registry
