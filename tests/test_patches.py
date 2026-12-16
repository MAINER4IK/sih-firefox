import tempfile
import unittest
from pathlib import Path

from support import patch_context

from sih_firefox.constants import CHROME_EXTENSION_ID
from sih_firefox.errors import PatchTargetError
from sih_firefox.patching.js import (
    BackgroundHooksPatch,
    ExtensionUrlPatch,
    GetUrlPatch,
    MessagingIdPatch,
    PreludePatch,
    SihIdInjectionPatch,
    SihIdValidatorPatch,
    insert_prelude,
    patch_extension_urls,
    patch_geturl,
    patch_messaging_id,
)
from sih_firefox.patching.web import (
    AssetFetchPatch,
    CssExtensionUrlPatch,
    HtmlCompatShimPatch,
    SdaDiagnosticsPatch,
    SourceMapPatch,
)


class PureFunctionTests(unittest.TestCase):
    def test_extension_url_concat_forms(self):
        text = ('"chrome-extension://".concat(chrome.runtime.id,"/a") '
                '`chrome-extension://${chrome.runtime.id}/b`')
        new, count = patch_extension_urls(text)
        self.assertEqual(count, 2)
        self.assertIn('__SIH_FX_URL__("/a")', new)
        self.assertIn('${__SIH_FX_EXTBASE__()}/b', new)

    def test_concat_after_quoted_markup_keeps_the_literal_closed(self):
        # 2.11.x writes '<img src="chrome-extension://'.concat(SIHID, path):
        # the quote before chrome-extension:// is page markup, not the delimiter.
        new, count = patch_extension_urls(
            "'<img src=\"chrome-extension://'.concat(SIHID,'/assets/logo.svg\" />')")
        self.assertEqual(count, 1)
        self.assertEqual(
            new,
            "'<img src=\"' + __SIH_FX_EXTBASE__().concat("
            "'/assets/logo.svg\" />')")

    def test_concat_after_an_escaped_quote_keeps_the_literal_closed(self):
        # A url(\'...\') fragment inside a single-quoted string: the quote before
        # chrome-extension:// is escaped content, the following one closes it.
        new, count = patch_extension_urls(
            "'url(\\'chrome-extension://'.concat(SIHID,\"/assets/frame.svg')")
        self.assertEqual(count, 1)
        self.assertEqual(
            new,
            "'url(\\'' + __SIH_FX_EXTBASE__().concat(\"/assets/frame.svg')")

    def test_concat_after_a_closed_call_keeps_the_call(self):
        # '...chrome-extension://').concat(SIHID, path): the literal is an
        # argument of an earlier call; the ')' closing that call must stay.
        new, count = patch_extension_urls(
            "$J('<img src=\"chrome-extension://').concat(SIHID,'/a.svg')")
        self.assertEqual(count, 1)
        self.assertEqual(
            new,
            "$J('<img src=\"' + __SIH_FX_EXTBASE__()).concat('/a.svg')")

    def test_plain_literal_with_chrome_id(self):
        new, count = patch_extension_urls(
            f'"chrome-extension://{CHROME_EXTENSION_ID}/assets"')
        self.assertEqual(count, 1)
        self.assertEqual(new, '__SIH_FX_EXTBASE__()+"/assets"')

    def test_extension_origin_comparison(self):
        new, count = patch_extension_urls(
            'origin=="chrome-extension://".concat(chrome.runtime.id)')
        self.assertEqual(count, 1)
        self.assertEqual(new, 'origin==__SIH_FX_EXTBASE__()')

    def test_literal_prefixed_concat_with_sihid(self):
        new, count = patch_extension_urls(
            "// $J.getJSON('chrome-extension://' + SIHID + '/assets/bots.json', f)")
        self.assertEqual(count, 1)
        self.assertIn("__SIH_FX_EXTBASE__() + '/assets/bots.json'", new)
        self.assertNotIn('chrome-extension://', new)

    def test_geturl(self):
        new, count = patch_geturl('chrome.runtime.getURL("a")')
        self.assertEqual(count, 1)
        self.assertEqual(new, '__SIH_FX_GETURL__("a")')

    def test_messaging_id_is_dropped(self):
        new, count = patch_messaging_id('chrome.runtime.sendMessage(SIHID,{a:1})')
        self.assertEqual(count, 1)
        self.assertEqual(new, 'chrome.runtime.sendMessage({a:1})')

    def test_prelude_goes_after_use_strict(self):
        prelude = 'var __SIH_FX_EXTBASE__=function(){};\n'
        text = '"use strict";\nvar x = 1;'
        new, count = insert_prelude(text, prelude)
        self.assertEqual(count, 1)
        self.assertTrue(new.startswith('"use strict";\nvar __SIH_FX_EXTBASE__'))
        self.assertLess(new.index('__SIH_FX_EXTBASE__'), new.index('var x = 1;'))

    def test_prelude_goes_first_without_strict(self):
        new, count = insert_prelude('var x = 1;', '/* prelude */\n')
        self.assertEqual(count, 1)
        self.assertTrue(new.startswith('/* prelude */'))


class FilePatchTests(unittest.TestCase):
    def test_extension_urls_are_rewritten_on_disk(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            context = patch_context(root, {'js/a.js': '"chrome-extension://".concat(SIHID,"/a")'})
            outcome = ExtensionUrlPatch().apply(context)
            self.assertEqual(outcome.matches, 1)
            self.assertEqual(outcome.changed_files, ['js/a.js'])
            self.assertIn('__SIH_FX_URL__("/a")', (root / 'out' / 'js' / 'a.js').read_text())

    def test_geturl_patch(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary),
                                    {'js/a.js': 'var x=chrome.runtime.getURL("a");'})
            self.assertEqual(GetUrlPatch().apply(context).matches, 1)

    def test_messaging_id_skips_page_world_scripts(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {
                'js/siteExt/hook.js': 'chrome.runtime.sendMessage(SIHID,{})',
                'js/app.js': 'chrome.runtime.sendMessage(SIHID,{})',
            })
            outcome = MessagingIdPatch().apply(context)
            self.assertEqual(outcome.matches, 1)
            self.assertEqual(outcome.changed_files, ['js/app.js'])
            self.assertIn('sendMessage(SIHID',
                          (Path(temporary) / 'out' / 'js' / 'siteExt' / 'hook.js')
                          .read_text())

    def test_sihid_validator_and_injection(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {
                'js/bg.js': ('var v=/^[a-p]{32}$/;window.SIHID=chrome.runtime.id;'
                             'var s=`${chrome.runtime.id}`;'),
            })
            validator = SihIdValidatorPatch().apply(context)
            injection = SihIdInjectionPatch().apply(context)
            self.assertEqual(validator.matches, 1)
            self.assertGreaterEqual(injection.matches, 2)
            text = (Path(temporary) / 'out' / 'js' / 'bg.js').read_text()
            self.assertIn('__SIH_FX_UUID__', text)

    def test_background_hooks_only_in_background_bundles(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {
                'bundle/js/background.js': (
                    'chrome.runtime.onMessageExternal.addListener(f);'
                    'chrome.runtime.onConnectExternal.removeListener(f);'
                    'addListener(f, "extraHeaders");'),
                'js/app.js': 'chrome.runtime.onMessageExternal.addListener(f);',
            })
            outcome = BackgroundHooksPatch().apply(context)
            self.assertEqual(outcome.changed_files, ['bundle/js/background.js'])
            text = (Path(temporary) / 'out' / 'bundle' / 'js' / 'background.js').read_text()
            self.assertIn('self.__SIH_ON_EXTERNAL__(', text)
            self.assertIn('self.__SIH_OFF_EXTERNAL_CONNECT__(', text)
            self.assertNotIn('extraHeaders', text)

    def test_prelude_is_inserted_only_where_helpers_are_used(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {
                'js/a.js': '"use strict";\n__SIH_FX_GETURL__("x");',
                'js/b.js': 'var b=1;',
            })
            outcome = PreludePatch().apply(context)
            self.assertEqual(outcome.matches, 1)
            self.assertEqual(outcome.changed_files, ['js/a.js'])
            self.assertTrue((Path(temporary) / 'out' / 'js' / 'a.js')
                            .read_text().startswith('"use strict";\n'))


class AssetPatchTests(unittest.TestCase):
    def test_asset_fetch_and_icon_keys(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {
                'js/angular/main.js': (
                    'function a(o){return(yield fetch(o)).text()}'
                    'const n=e.replace(/\\.svg$/,"");'),
                'js/other.js': 'var other=1;',
            })
            outcome = AssetFetchPatch().apply(context)
            self.assertEqual(outcome.matches, 2)
            text = (Path(temporary) / 'out' / 'js' / 'angular' / 'main.js').read_text()
            self.assertIn('__SIH_FX_FETCH_ASSET__(o)', text)
            self.assertIn('.replace(/^\\/+/,"")', text)

    def test_missing_asset_targets_are_visible(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {'js/a.js': 'var a=1;'})
            self.assertEqual(AssetFetchPatch().apply(context).matches, 0)

    def test_sda_diagnostics(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {
                'dist/assets/popup.js':
                    'text:n("sda.status_messages.import_failed")',
            })
            outcome = SdaDiagnosticsPatch().apply(context)
            self.assertEqual(outcome.matches, 1)
            text = (Path(temporary) / 'out' / 'dist' / 'assets' / 'popup.js').read_text()
            self.assertIn('no response from background', text)


class SourceMapPatchTests(unittest.TestCase):
    def test_drops_only_references_to_missing_maps(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {
                'js/a.js': 'var a=1;\n//# sourceMappingURL=a.js.map\n',
                'js/a.js.map': '{}',
                'js/b.js': 'var b=1;\n//# sourceMappingURL=missing.map\n',
                'js/c.js': 'var c=1;\n//# sourceMappingURL=https://x.test/c.map\n',
                'js/d.js': 'var d=1;\n//# sourceMappingURL=data:application/json,{}\n',
                'css/e.css': 'a{}\n/*# sourceMappingURL=gone.css.map */\n',
            })
            outcome = SourceMapPatch().apply(context)
            self.assertEqual(outcome.matches, 2)
            base = Path(temporary) / 'out'
            self.assertIn('sourceMappingURL=a.js.map', (base / 'js' / 'a.js').read_text())
            self.assertNotIn('sourceMappingURL', (base / 'js' / 'b.js').read_text())
            self.assertIn('sourceMappingURL=https://x.test/c.map',
                          (base / 'js' / 'c.js').read_text())
            self.assertIn('data:application/json',
                          (base / 'js' / 'd.js').read_text())
            self.assertNotIn('sourceMappingURL', (base / 'css' / 'e.css').read_text())

    def test_missing_references_are_not_an_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {'js/a.js': 'var a=1;'})
            self.assertEqual(SourceMapPatch().apply(context).matches, 0)


class CssPatchTests(unittest.TestCase):
    def test_rewrites_extension_urls_relative_to_the_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {
                'css/app.css': 'a{background:url("chrome-extension://__MSG_@@extension_id__/a.png")}',
                'dist/assets/deep.css': 'a{background:url("chrome-extension://__MSG_@@extension_id__/a.png")}',
            })
            outcome = CssExtensionUrlPatch().apply(context)
            self.assertEqual(outcome.matches, 2)
            base = Path(temporary) / 'out'
            self.assertIn('url("../a.png")', (base / 'css' / 'app.css').read_text())
            self.assertIn('url("../../a.png")',
                          (base / 'dist' / 'assets' / 'deep.css').read_text())


class HtmlPatchTests(unittest.TestCase):
    def test_injects_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {
                'dist/index.html': '<html><head><title>x</title></head></html>',
            })
            first = HtmlCompatShimPatch().apply(context)
            second = HtmlCompatShimPatch().apply(context)
            self.assertEqual(first.matches, 1)
            self.assertEqual(second.matches, 1)
            text = (Path(temporary) / 'out' / 'dist' / 'index.html').read_text()
            self.assertEqual(text.count('/firefox/compat.js'), 1)
            self.assertIn('<head><script src="/firefox/compat.js"></script>', text)

    def test_missing_page_is_not_fatal(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {'js/a.js': 'var a=1;'})
            self.assertEqual(HtmlCompatShimPatch().apply(context).matches, 0)

    def test_page_without_head_is_a_patch_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {'dist/index.html': '<html></html>'})
            with self.assertRaises(PatchTargetError):
                HtmlCompatShimPatch().apply(context)


if __name__ == '__main__':
    unittest.main()
