"""Exception hierarchy of SIH-Firefox.

Every failure that a caller can act on has a specific type; the build itself is
fail-loud by design: a patch that no longer finds its target raises
``PatchTargetError`` instead of silently producing a broken package.
"""

from __future__ import annotations


class SihFirefoxError(Exception):
    """Base class for every error raised by this project."""


class PackageError(SihFirefoxError):
    """The Chrome package is missing files, malformed or unsupported."""


class VersionError(SihFirefoxError):
    """A version string or manifest version could not be interpreted."""


class CrxError(SihFirefoxError):
    """A CRX/ZIP payload is corrupt, unsupported or has an unsafe layout."""


class DownloadError(SihFirefoxError):
    """A package could not be downloaded or did not match its metadata."""


class VersionUnavailableError(DownloadError):
    """A source explicitly does not offer the requested version.

    This is different from a transport failure: the network may be down (that is
    a plain ``DownloadError``), but here the source answered and the version is
    not in its catalog.  Only this error may be recorded as ``unavailable``.
    """


class PatchError(SihFirefoxError):
    """A patch failed in an unexpected way (regex error, I/O error...)."""


class PatchTargetError(PatchError):
    """A required patch found no target in the source tree.

    This is the guard against silently shipping a package whose minified
    bundles changed: the build must stop instead of emitting a half-patched
    extension.
    """

    def __init__(self, patch_id: str, description: str, detail: str = '') -> None:
        self.patch_id = patch_id
        self.description = description
        self.detail = detail
        message = f'patch {patch_id} ({description}) found no target'
        if detail:
            message += f': {detail}'
        super().__init__(message)


class BuildError(SihFirefoxError):
    """The build completed but is not usable (missing shim, bad manifest...)."""
