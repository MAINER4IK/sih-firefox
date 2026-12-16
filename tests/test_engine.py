import json
import tempfile
import unittest
from pathlib import Path

from support import patch_context

from sih_firefox.errors import PatchError, PatchTargetError
from sih_firefox.patching.base import Patch, PatchOutcome
from sih_firefox.patching.engine import PatchEngine
from sih_firefox.patching.registry import (
    LEGACY_PROFILE,
    MODERN_PROFILE,
    PatchRegistry,
    build_default_registry,
)
from sih_firefox.version import ExtensionVersion


class DummyPatch(Patch):
    def __init__(self, patch_id, stage, matches=1, required=True, error=None):
        self.id = patch_id
        self.description = f'dummy {patch_id}'
        self.stage = stage
        self.required = required
        self.matches_count = matches
        self.error = error
        self.calls = []

    def apply(self, context):
        self.calls.append(self.id)
        if self.error is not None:
            raise self.error
        return PatchOutcome(self.id, matches=self.matches_count)


class RegistryTests(unittest.TestCase):
    def test_default_registry_order(self):
        registry = build_default_registry()
        self.assertEqual(registry.ids(), [
            'js.extension-urls',
            'js.geturl',
            'js.messaging-id',
            'js.sihid-validator',
            'js.sihid-injection',
            'js.background-hooks',
            'js.prelude',
            'assets.fetch-through-background',
            'sda.import-diagnostics',
            'sourcemaps.stale',
            'css.extension-urls',
            'html.compat-shim',
        ])

    def test_duplicate_id_is_rejected(self):
        registry = PatchRegistry(patches=[])
        registry.register(DummyPatch('a', 10))
        with self.assertRaises(ValueError):
            registry.register(DummyPatch('a', 20))

    def test_profiles(self):
        registry = build_default_registry()
        self.assertIs(registry.profile_for(ExtensionVersion.parse('2.15.0')),
                      MODERN_PROFILE)
        self.assertIs(registry.profile_for(ExtensionVersion.parse('2.14.10')),
                      LEGACY_PROFILE)
        self.assertIs(registry.profile_for(ExtensionVersion.parse('2.0.0')),
                      LEGACY_PROFILE)

    def test_no_profile_is_none_when_none_applies(self):
        registry = PatchRegistry(patches=[], profiles=[])
        self.assertIsNone(registry.profile_for(ExtensionVersion.parse('2.15.0')))

    def test_legacy_profile_relaxes_enhancement_patches(self):
        registry = build_default_registry()
        asset = next(p for p in registry.patches if p.id == 'assets.fetch-through-background')
        sda = next(p for p in registry.patches if p.id == 'sda.import-diagnostics')
        modern = ExtensionVersion.parse('2.15.0')
        legacy = ExtensionVersion.parse('2.9.14')
        self.assertTrue(registry.required_in(asset, modern))
        self.assertFalse(registry.required_in(asset, legacy))
        self.assertTrue(registry.required_in(sda, modern))
        self.assertFalse(registry.required_in(sda, legacy))


class EngineTests(unittest.TestCase):
    def _context(self, temporary):
        return patch_context(Path(temporary), {'js/a.js': 'var a=1;'})

    def test_runs_patches_in_stage_order(self):
        first = DummyPatch('late', 60)
        second = DummyPatch('early', 10)
        registry = PatchRegistry(patches=[first, second])
        with tempfile.TemporaryDirectory() as temporary:
            run = PatchEngine(registry, self._context(temporary).logger).run(
                self._context(temporary))
        self.assertEqual(second.calls, ['early'])
        self.assertEqual(first.calls, ['late'])
        self.assertEqual([outcome.patch_id for outcome in run.outcomes],
                         ['early', 'late'])

    def test_required_patch_without_matches_fails_the_build(self):
        registry = PatchRegistry(patches=[DummyPatch('needed', 10, matches=0)])
        with tempfile.TemporaryDirectory() as temporary:
            context = self._context(temporary)
            run = PatchEngine(registry, context.logger).run(context)
        self.assertEqual(len(run.errors), 1)
        self.assertIn('needed', run.errors[0])
        self.assertIn('matched nothing', run.errors[0])

    def test_optional_patch_may_match_nothing(self):
        registry = PatchRegistry(patches=[DummyPatch('extra', 10, matches=0,
                                                     required=False)])
        with tempfile.TemporaryDirectory() as temporary:
            context = self._context(temporary)
            run = PatchEngine(registry, context.logger).run(context)
        self.assertEqual(run.errors, [])

    def test_legacy_profile_makes_a_missing_patch_acceptable(self):
        patch = DummyPatch('assets.fetch-through-background', 20, matches=0)
        registry = PatchRegistry(patches=[patch])
        with tempfile.TemporaryDirectory() as temporary:
            context = patch_context(Path(temporary), {}, version='2.14.10')
            run = PatchEngine(registry, context.logger).run(context)
        self.assertEqual(run.errors, [])

    def test_patch_target_error_is_collected_and_others_still_run(self):
        broken = DummyPatch('broken', 10,
                            error=PatchTargetError('broken', 'test patch'))
        later = DummyPatch('later', 20)
        registry = PatchRegistry(patches=[broken, later])
        with tempfile.TemporaryDirectory() as temporary:
            context = self._context(temporary)
            run = PatchEngine(registry, context.logger).run(context)
        self.assertEqual(later.calls, ['later'])
        self.assertEqual(len(run.errors), 1)
        self.assertIn('broken', run.errors[0])

    def test_unexpected_patch_error_is_collected(self):
        registry = PatchRegistry(patches=[
            DummyPatch('bad', 10, error=PatchError('regex blew up'))])
        with tempfile.TemporaryDirectory() as temporary:
            context = self._context(temporary)
            run = PatchEngine(registry, context.logger).run(context)
        self.assertEqual(run.errors, ['regex blew up'])


if __name__ == '__main__':
    unittest.main()
