"""JavaScript patches applied to the copied Chrome package.

Every regex here was verified against SIH 2.15.0 through 2.15.2.  The patch classes keep the
exact replacement order of the original builder; the integration test compares
the resulting tree byte for byte with the previous release.
"""

from __future__ import annotations

import re
from typing import Sequence

from ..constants import BACKGROUND_BUNDLES, FIREFOX_DIR
from .base import FilePatch, PatchContext, PatchOutcome

# Scripts injected into the web page (MAIN world): they must keep Chrome's
# sendMessage(extensionId, ...) signature, the bridge strips the id at runtime.
PAGE_WORLD = re.compile(
    r'^js/(?:siteExt/[^/]+\.js'
    r'|[^/]+\.script\.js'
    r'|PriceQueue\.js'
    r'|angular/.*\.js'
    r'|otherMarkets/.*\.early\.js)$'
)

JS_SUFFIXES: Sequence[str] = ('.js',)
TOP_LEVEL_SKIP: Sequence[str] = (FIREFOX_DIR, '_locales')

RE_EXT_CONCAT = re.compile(
    r'''(?P<pre>["'`]?)chrome-extension://(?P<q>["'`])(?P<paren>\)?)\.concat\('''
    r'''\s*(?P<id>[A-Za-z_$][\w$.#]*)\s*,\s*''')
RE_EXT_BARE_ID = re.compile(
    r'''(["'`])chrome-extension://\1\.concat\(\s*(?:chrome\.runtime\.id|SIHID)\s*\)''')
RE_EXT_TPL = re.compile(r'chrome-extension://\$\{[^{}]*\}')
RE_EXT_PLAIN_ID = re.compile(r'"chrome-extension://cmeakgjggjdlcpncigglobpjbkabhmjl')
# Older bundles (2.11.x) build the URL as '"chrome-extension://" + SIHID + path'
# instead of .concat(); the shape only survives in a commented-out block, but the
# post-build check must still see a clean package.
RE_EXT_LITERAL_ID = re.compile(
    r'''(["'`])chrome-extension://\1\s*\+\s*'''
    r'''(?:window\.)?(?:SIHID|chrome\.runtime\.id)\b''')
RE_ID_ARG = re.compile(r'(\b(?:sendMessage|connect)\()\s*'
                       r'(?:SIHID|window\.SIHID|chrome\.runtime\.id|this\.SIHID)\s*,\s*')
RE_GETURL = re.compile(r'chrome\.runtime\.getURL\(')
RE_SIHID_VALIDATOR = re.compile(re.escape(r'/^[a-p]{32}$/'))
RE_INJECTED_SIHID = re.compile(r'\$\{chrome\.runtime\.id\}')
RE_IS_STRICT = re.compile(r'^(?:\ufeff)?(?:\s|//[^\n]*\n|/\*.*?\*/)*(["\'])use strict\1\s*;')


def _escaped_at(text: str, index: int) -> bool:
    """True when the character at ``index`` is behind an odd backslash run."""
    backslashes = 0
    position = index - 1
    while position >= 0 and text[position] == '\\':
        backslashes += 1
        position -= 1
    return backslashes % 2 == 1


def _ext_concat_sub(match: re.Match[str]) -> str:
    """Rewrite ``"chrome-extension://".concat(<id>, "/path")`` expressions.

    Two layouts exist in the bundle:

    * the literal is exactly the prefix -> ``__SIH_FX_URL__(<path>)``; the
      helper drops the id argument by itself;
    * the literal merely *ends* with the prefix (the id was split out of a
      longer string) -> keep the literal and append the runtime base.

    The first branch is only valid when the quote before ``chrome-extension://``
    really opens the literal.  In ``url(\\'chrome-extension://'`` (2.11.x) that
    quote is escaped content of the surrounding string, not a delimiter: taking
    it for one swallowed the closing quote and produced invalid JavaScript, so
    such occurrences take the second branch like any other longer literal.
    """
    quote = match.group('q')
    if match.group('pre') == quote and not _escaped_at(match.string, match.start()):
        return '__SIH_FX_URL__('
    if quote == '`':
        return match.group('pre') + '${__SIH_FX_EXTBASE__()}`' + match.group('paren') + '.concat('
    return match.group('pre') + quote + ' + __SIH_FX_EXTBASE__()' + match.group('paren') + '.concat('


def patch_extension_urls(text: str) -> tuple[str, int]:
    """``chrome-extension://<id>/<path>`` -> runtime base + path."""
    count = 0
    text, hits = RE_EXT_CONCAT.subn(_ext_concat_sub, text)
    count += hits
    # "chrome-extension://".concat(chrome.runtime.id)  (origin comparison)
    text, hits = RE_EXT_BARE_ID.subn('__SIH_FX_EXTBASE__()', text)
    count += hits
    # `chrome-extension://${expr}/path`
    text, hits = RE_EXT_TPL.subn('${__SIH_FX_EXTBASE__()}', text)
    count += hits
    # "chrome-extension://cmeak.../assets" (plain string literal)
    text, hits = RE_EXT_PLAIN_ID.subn('__SIH_FX_EXTBASE__()+"', text)
    count += hits
    # 'chrome-extension://' + SIHID + '/assets'  (older bundle layout)
    text, hits = RE_EXT_LITERAL_ID.subn('__SIH_FX_EXTBASE__()', text)
    count += hits
    return text, count


def patch_geturl(text: str) -> tuple[str, int]:
    return RE_GETURL.subn('__SIH_FX_GETURL__(', text)


def patch_messaging_id(text: str) -> tuple[str, int]:
    """Firefox: ``sendMessage(<own id>, msg)`` does not reach the extension."""
    return RE_ID_ARG.subn(r'\1', text)


def insert_prelude(text: str, prelude: str) -> tuple[str, int]:
    """Insert helpers behind an existing ``use strict`` directive prologue."""
    match = RE_IS_STRICT.match(text)
    if match:
        position = match.end()
        return text[:position] + '\n' + prelude + text[position:], 1
    return prelude + text, 1


def is_page_world(relative: str) -> bool:
    return bool(PAGE_WORLD.match(relative))


class ExtensionUrlPatch(FilePatch):
    id = 'js.extension-urls'
    description = 'chrome-extension://<id>/ URLs become the runtime moz-extension base'
    stage = 10
    suffixes = JS_SUFFIXES
    skip_top_level = TOP_LEVEL_SKIP

    def transform(self, text: str, relative: str, context: PatchContext) -> tuple[str, int]:
        return patch_extension_urls(text)


class GetUrlPatch(FilePatch):
    id = 'js.geturl'
    description = 'chrome.runtime.getURL() calls go through the runtime base helper'
    stage = 11
    suffixes = JS_SUFFIXES
    skip_top_level = TOP_LEVEL_SKIP

    def transform(self, text: str, relative: str, context: PatchContext) -> tuple[str, int]:
        return patch_geturl(text)


class MessagingIdPatch(FilePatch):
    id = 'js.messaging-id'
    description = 'drop the extension id argument from sendMessage/connect'
    stage = 12
    suffixes = JS_SUFFIXES
    skip_top_level = TOP_LEVEL_SKIP

    def transform(self, text: str, relative: str, context: PatchContext) -> tuple[str, int]:
        if is_page_world(relative):
            return text, 0
        return patch_messaging_id(text)


class SihIdValidatorPatch(FilePatch):
    id = 'js.sihid-validator'
    description = 'accept the moz-extension UUID in the SIHID validator'
    stage = 13
    suffixes = JS_SUFFIXES
    skip_top_level = TOP_LEVEL_SKIP
    required = False

    def transform(self, text: str, relative: str, context: PatchContext) -> tuple[str, int]:
        return RE_SIHID_VALIDATOR.subn(
            r'/^(?:[a-p]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-'
            r'[0-9a-f]{4}-[0-9a-f]{12})$/i', text)


class SihIdInjectionPatch(FilePatch):
    id = 'js.sihid-injection'
    description = 'inject the runtime UUID as SIHID instead of the add-on id'
    stage = 14
    suffixes = JS_SUFFIXES
    skip_top_level = TOP_LEVEL_SKIP
    required = False

    def transform(self, text: str, relative: str, context: PatchContext) -> tuple[str, int]:
        count = 0
        text, hits = RE_INJECTED_SIHID.subn('${window.__SIH_FX_UUID__||chrome.runtime.id}', text)
        count += hits
        if not is_page_world(relative):
            text, hits = re.subn(r'window\.SIHID\s*=\s*chrome\.runtime\.id',
                                 'window.SIHID=window.__SIH_FX_UUID__||chrome.runtime.id', text)
            count += hits
            text, hits = re.subn(r'SIHID:\s*chrome\.runtime\.id',
                                 'SIHID:window.__SIH_FX_UUID__||chrome.runtime.id', text)
            count += hits
            text, hits = re.subn(r'"\s*\+\s*chrome\.runtime\.id\s*\+\s*"',
                                 '"+(window.__SIH_FX_UUID__||chrome.runtime.id)+"', text)
            count += hits
        return text, count


class BackgroundHooksPatch(FilePatch):
    id = 'js.background-hooks'
    description = 'route external messaging hooks through the compatibility layer'
    stage = 15
    suffixes = JS_SUFFIXES
    skip_top_level = TOP_LEVEL_SKIP
    replacements = (
        (re.compile(r'chrome\.runtime\.onMessageExternal\.addListener\('),
         'self.__SIH_ON_EXTERNAL__('),
        (re.compile(r'chrome\.runtime\.onConnectExternal\.addListener\('),
         'self.__SIH_ON_EXTERNAL_CONNECT__('),
        (re.compile(r'chrome\.runtime\.onMessageExternal\.removeListener\('),
         'self.__SIH_OFF_EXTERNAL__('),
        (re.compile(r'chrome\.runtime\.onConnectExternal\.removeListener\('),
         'self.__SIH_OFF_EXTERNAL_CONNECT__('),
        # "extraHeaders" is Chrome only and throws a TypeError in Firefox.
        (re.compile(r',\s*"extraHeaders"'), ''),
        (re.compile(r",\s*'extraHeaders'"), ''),
    )

    def transform(self, text: str, relative: str, context: PatchContext) -> tuple[str, int]:
        if relative not in BACKGROUND_BUNDLES:
            return text, 0
        count = 0
        for pattern, replacement in self.replacements:
            text, hits = pattern.subn(replacement, text)
            count += hits
        return text, count


class PreludePatch(FilePatch):
    id = 'js.prelude'
    description = 'insert the runtime helper prelude where the bundle needs it'
    stage = 16
    suffixes = JS_SUFFIXES
    skip_top_level = TOP_LEVEL_SKIP

    def transform(self, text: str, relative: str, context: PatchContext) -> tuple[str, int]:
        needs_prelude = ('__SIH_FX_URL__' in text or '__SIH_FX_GETURL__' in text
                         or '__SIH_FX_EXTBASE__' in text)
        if not needs_prelude:
            return text, 0
        return insert_prelude(text, context.prelude)
