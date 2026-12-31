import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('scope',Path(__file__).with_name('ios-ci-scope.py'))
scope=importlib.util.module_from_spec(spec);spec.loader.exec_module(scope)


class ScopeTests(unittest.TestCase):
    def test_only_signer_and_documentation_skip_compilation(self):
        self.assertFalse(scope.needs_compile(['scripts/native/ios_signing.py','docs/development/mobile-builds.md']))
        for path in ('scripts/native/ios_compiler.py','scripts/native/ios_contract.py',
                     'apps/mobile/package.json','pnpm-lock.yaml'):
            self.assertTrue(scope.needs_compile([path]))
        self.assertTrue(scope.needs_compile([]))

    def test_expo_delivery_with_identical_native_jobs(self):
        before = 'name: CI\non: push\njobs:\n  native: x\n  check:\n    run: tests'
        after = before.replace('name: CI','name: TNYX MOBILE CI').replace('run: tests','run: card')
        self.assertEqual(scope.native_jobs(before), scope.native_jobs(after))
        self.assertNotEqual(scope.native_jobs(before), scope.native_jobs(after.replace('native: x','native: y')))
        self.assertFalse(scope.needs_compile(['apps/mobile/eas.json','.github/workflows/mobile.yml'], True))
        self.assertTrue(scope.needs_compile(['apps/mobile/app.config.js'], True))

    def test_control_plane_changes_preserve_accepted_native_compilation(self):
        self.assertFalse(scope.needs_compile(['scripts/codespaces/live_runtime.py',
            '.github/workflows/expo-pr-preview.yml','.ai/current.md']))
        self.assertTrue(scope.needs_compile(['scripts/codespaces/live_runtime.py',
            'apps/mobile/app.config.ts']))
        for workflow in ('.github/workflows/mobile.yml','.github/workflows/mobile-qa-build.yml'):
            self.assertTrue(scope.needs_compile([workflow]))
