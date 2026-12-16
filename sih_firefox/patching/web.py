"""Non-JavaScript patches: assets, diagnostics, source maps, CSS and HTML."""

from __future__ import annotations

import os
import re
from pathlib import Path

from ..constants import FIREFOX_DIR
from ..errors import PatchTargetError
from .base import FilePatch, Patch, PatchContext, PatchOutcome

# --- Page-world asset loading ------------------------------------------------

ASSET_FETCH_OLD = 'return(yield fetch(o)).text()'
ASSET_FETCH_NEW = 'return(yield __SIH_FX_FETCH_ASSET__(o))'
ASSET_KEY_OLD = r'const n=e.replace(/\.svg$/,"")'
ASSET_KEY_NEW = r'const n=e.replace(/\.svg$/,"").replace(/^\/+/,"")'


class AssetFetchPatch(Patch):
    """Route page-world fetches of moz-extension assets through the background.

    Chrome lets web pages ``fetch()`` web_accessible_resources; Firefox does not
    add CORS headers to ``moz-extension://`` responses, so the injected Angular
    UI lost all svg icons and sounds.
    """

    id = 'assets.fetch-through-background'
    description = 'route moz-extension asset reads through the background'
    stage = 20

    def apply(self, context: PatchContext) -> PatchOutcome:
        outcome = PatchOutcome(self.id)
        for path in context.iter_files(('.js',)):
            relative = context.rel(path)
            text = context.read_text_lossy(path)
            fetches = text.count(ASSET_FETCH_OLD)
            keys = text.count(ASSET_KEY_OLD)
            if not (fetches or keys):
                continue
            text = text.replace(ASSET_FETCH_OLD, ASSET_FETCH_NEW)
            # Chrome normalises "assets//sihKeys/x.svg"; moz-extension does not,
            # so icon keys arrive with a leading slash and the file 404s.
            text = text.replace(ASSET_KEY_OLD, ASSET_KEY_NEW)
            context.write_text(path, text)
            outcome.matches += fetches + keys
            outcome.changed_files.append(relative)
            context.logger.info(
                f'[asset] {relative}: {fetches} fetch(es) through background, '
                f'{keys} icon key(s) normalised')
        return outcome


# --- SDA import diagnostics --------------------------------------------------

SDA_FAIL_OLD = 'text:n("sda.status_messages.import_failed")'
SDA_FAIL_NEW = ('text:n("sda.status_messages.import_failed")+" ["+'
                '(E?(E.message||E.error||"unknown error"):'
                '"no response from background")+"]"')


class SdaDiagnosticsPatch(Patch):
    """Surface the real SDA import failure reason in the popup dialog."""

    id = 'sda.import-diagnostics'
    description = 'show the background SDA import failure reason in the popup'
    stage = 30

    def apply(self, context: PatchContext) -> PatchOutcome:
        outcome = PatchOutcome(self.id)
        for path in context.iter_files(('.js',)):
            text = context.read_text_lossy(path)
            if SDA_FAIL_OLD not in text:
                continue
            relative = context.rel(path)
            context.write_text(path, text.replace(SDA_FAIL_OLD, SDA_FAIL_NEW))
            outcome.matches += 1
            outcome.changed_files.append(relative)
            context.logger.info(f'[sda] import failure reason exposed in {relative}')
        return outcome


# --- Stale source maps -------------------------------------------------------

RE_SOURCEMAP_JS = re.compile(r'[ \t]*//[#@][ \t]*sourceMappingURL=([^\s\'"]+)[ \t]*')
RE_SOURCEMAP_CSS = re.compile(r'[ \t]*/\*[#@][ \t]*sourceMappingURL=([^\s*]+)[ \t]*\*/')


class SourceMapPatch(Patch):
    """Remove sourceMappingURL comments whose map is not in the package.

    The Chrome build references maps it never shipped (``jquery-1.10.2.min.map``,
    ``plugins.js.map``, ...).  Firefox DevTools then logs a NetworkError for
    every such script.
    """

    id = 'sourcemaps.stale'
    description = 'drop references to source maps that are not packaged'
    stage = 40
    required = False

    def apply(self, context: PatchContext) -> PatchOutcome:
        outcome = PatchOutcome(self.id)
        removed: list[tuple[str, str]] = []
        for path in context.iter_files(('.js', '.css')):
            pattern = RE_SOURCEMAP_JS if path.suffix == '.js' else RE_SOURCEMAP_CSS
            text = context.read_text_lossy(path)

            def keep(match: re.Match[str], base: Path = path.parent) -> str:
                target = match.group(1)
                if target.startswith(('data:', 'http://', 'https://', '//')):
                    return match.group(0)
                if os.path.exists(os.path.normpath(os.path.join(base, target))):
                    return match.group(0)
                removed.append((context.rel(path), target))
                return ''

            updated = pattern.sub(keep, text)
            if updated != text:
                context.write_text(path, updated)
                outcome.changed_files.append(context.rel(path))
        outcome.matches = len(removed)
        if removed:
            files = ', '.join(sorted({name for name, _ in removed}))
            outcome.detail = f'{len(removed)} references in {files}'
            context.logger.info('[sourcemap] dropped '
                                f'{len(removed)} references to missing maps: {files}')
        else:
            context.logger.info('[sourcemap] no stale sourceMappingURL references')
        return outcome


# --- CSS ---------------------------------------------------------------------

RE_CSS_EXTENSION_URL = re.compile(r'chrome-extension://__MSG_@@extension_id__/')


class CssExtensionUrlPatch(Patch):
    """``chrome-extension://__MSG_@@extension_id__/`` -> relative package path."""

    id = 'css.extension-urls'
    description = 'rewrite extension URLs in CSS to package-relative paths'
    stage = 50
    # A package may legitimately contain no such URL; leftover chrome-extension
    # references are still caught by the post-build check.
    required = False

    def apply(self, context: PatchContext) -> PatchOutcome:
        outcome = PatchOutcome(self.id)
        for path in context.iter_files(('.css',)):
            text = context.read_text(path)
            if 'chrome-extension://' not in text:
                continue
            relative_dir = path.parent.relative_to(context.paths.output_dir).as_posix()
            depth = 0 if relative_dir == '.' else relative_dir.count('/') + 1
            prefix = '../' * depth
            updated, count = RE_CSS_EXTENSION_URL.subn(prefix, text)
            if not count:
                continue
            context.write_text(path, updated)
            outcome.matches += count
            outcome.changed_files.append(context.rel(path))
        context.logger.info(
            f'[css] {outcome.matches} url() rewritten in {len(outcome.changed_files)} files')
        return outcome


# --- HTML --------------------------------------------------------------------

class HtmlCompatShimPatch(Patch):
    """Install the compatibility layer before the options page bundle."""

    id = 'html.compat-shim'
    description = 'load compat.js and dnr-client.js in the options page'
    stage = 60
    # Older packages may not have a standalone options page at all.
    required = False

    def apply(self, context: PatchContext) -> PatchOutcome:
        outcome = PatchOutcome(self.id)
        path = context.paths.output_dir / 'dist' / 'index.html'
        if not path.exists():
            outcome.detail = 'dist/index.html is not packaged'
            return outcome
        text = context.read_text(path)
        marker = f'/{FIREFOX_DIR}/compat.js'
        if marker in text:
            outcome.matches = 1
            outcome.detail = 'already present'
            return outcome
        tag = (f'<script src="/{FIREFOX_DIR}/compat.js"></script>'
               f'<script src="/{FIREFOX_DIR}/dnr-client.js"></script>')
        updated, count = re.subn(r'(<head[^>]*>)', r'\1' + tag, text, count=1)
        if not count:
            raise PatchTargetError(
                self.id, self.description, 'no <head> element in dist/index.html')
        context.write_text(path, updated)
        outcome.matches = 1
        outcome.changed_files.append(context.rel(path))
        context.logger.info('[html] compat shim injected into dist/index.html')
        return outcome
