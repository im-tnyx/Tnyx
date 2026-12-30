"""Compiler orchestration fixtures. These never execute CocoaPods or Xcode."""
import io
import json
import os
from pathlib import Path
import plistlib
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from ios_compiler import (Commands, MIN_DISK, SDK_VERSION, XCODE_VERSION, compile_app,
                          digest, environment, package_app, select_scheme, select_workspace)
from ios_contract import compiler_preflight, inspect_app_archive


def admitted(device=False):
    return dict(platform='ios', target='device' if device else 'simulator', head='a'*40,
        base='a'*40, trustedWorkflowRevision='a'*40, source='main', prNumber='',
        signing='persistent-test' if device else 'ephemeral', runId='123', runAttempt=1)


def macho(target='simulator', library=False):
    return struct.pack('<8I', 0xfeedfacf, 0x100000c, 0, 6 if library else 2, 1, 24, 0, 0) + \
        struct.pack('<6I', 0x32, 24, 7 if target == 'simulator' else 2, 0, 0, 0)


class CompilerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.calls = []
        self.target = 'simulator'
        self.fetched = 'a'*40

    def app(self, root):
        root.mkdir(parents=True)
        (root / 'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleIdentifier='dev.tnyx.preview',
            CFBundleExecutable='TNYXPreview', CFBundlePackageType='APPL')))
        (root / 'Expo.plist').write_bytes(plistlib.dumps({'EXUpdatesEnabled':False}))
        (root / 'main.jsbundle').write_bytes(b'fixture bundle')
        (root / 'TNYXPreview').write_bytes(macho(self.target))
        framework = root / 'Frameworks/hermes.framework'
        framework.mkdir(parents=True)
        (framework / 'hermes').write_bytes(macho(self.target, True))

    def command(self, args, *, cwd, timeout=120, capture=False):
        self.calls.append(args)
        if args[:2] == ['xcodebuild','-version']:
            return XCODE_VERSION
        if args[:1] == ['xcrun']:
            return SDK_VERSION
        if 'init' in args:
            source = Path(args[-1]); source.mkdir()
            (source/'apps/mobile').mkdir(parents=True)
            (source/'pnpm-lock.yaml').write_text('fixture lock')
            (source/'package.json').write_text(json.dumps({'packageManager':'pnpm@10.34.10'}))
            (source/'apps/mobile/package.json').write_text(json.dumps({'dependencies':{
                'expo':'58.1.3','react-native':'0.88.2'}}))
        if args == ['git','rev-parse','HEAD']:
            return self.fetched
        if 'prebuild' in args:
            ios = Path(cwd)/'ios'; ios.mkdir()
            (ios/'TNYXPreview.xcworkspace').mkdir()
        if args == ['pod','--version']:
            return '1.17.0'
        if args[:2] == ['pod','install']:
            (Path(cwd)/'Podfile.lock').write_text('fixture pods')
        if args[:2] == ['xcodebuild','-list']:
            return json.dumps({'workspace':{'schemes':['Pods', 'TNYXPreview']}})
        if args[:2] == ['xcodebuild','-workspace']:
            sdk='iphoneos' if self.target=='device' else 'iphonesimulator'
            self.app(self.work/'derived/Build/Products'/('Release-'+sdk)/'TNYXPreview.app')
        if args == ['node','--version']:
            return 'v24.22.3'
        if args == ['ruby','--version']:
            return 'ruby fixture'
        return ''

    def compile(self, device=False, revalidate=lambda: None, simulator_smoke=False):
        self.target = 'device' if device else 'simulator'
        with patch.dict(os.environ, {'RUNNER_ENVIRONMENT':'github-hosted'}), \
             patch('ios_compiler.platform.machine', return_value='arm64'), \
             patch('ios_compiler.shutil.disk_usage') as disk:
            disk.return_value.free = MIN_DISK
            return compile_app(admitted(device), self.work, run=self.command,
                               revalidate=revalidate, system='Darwin',simulator_smoke=simulator_smoke)

    def test_simulator_launch_and_shutdown_smoke_pipeline(self):
        original=self.command
        def smoke(args,**kwargs):
            if args[:4] == ['xcrun','simctl','list','devices']:
                return json.dumps({'devices':{'com.apple.CoreSimulator.SimRuntime.iOS-26-4':[
                    dict(isAvailable=True,name='iPhone Fixture',state='Shutdown',
                         udid='12345678-1234-1234-1234-123456789abc')]}})
            if args[:3] == ['xcrun','simctl','launch']:return 'dev.tnyx.preview: 42'
            return original(args,**kwargs)
        self.command=smoke
        _,receipt=self.compile(simulator_smoke=True)
        self.assertEqual(receipt['simulator']['status'],'LAUNCHED')
        self.assertTrue(any(c[:3]==['xcrun','simctl','shutdown'] for c in self.calls))

    def test_absent_pinned_simulator_records_launch_pending(self):
        original=self.command
        def smoke(args,**kwargs):
            if args[:4] == ['xcrun','simctl','list','devices']:return '{"devices":{}}'
            return original(args,**kwargs)
        self.command=smoke
        _,receipt=self.compile(simulator_smoke=True)
        self.assertEqual(receipt['simulator']['status'],'PENDING')

    def test_simulator_command_pipeline_captures_native_app_and_digest(self):
        artifact, receipt = self.compile()
        self.assertEqual(receipt['appArchiveSha256'],digest(artifact/'TNYX.app.zip'))
        self.assertEqual(receipt['inspection']['architecture'],'arm64')
        self.assertFalse(receipt['independentProvenance'])
        self.assertFalse(receipt['podResolutionFrozen'])
        self.assertIn('CODE_SIGNING_ALLOWED=NO',next(c for c in self.calls if c[:2]==['xcodebuild','-workspace']))
        self.assertTrue(any('--frozen-lockfile' in c for c in self.calls))
        self.assertTrue(any('pod' == c[0] and 'install' in c for c in self.calls))

    def test_xcode_preserves_cocoapods_configuration_product_directories(self):
        self.compile()
        build=next(c for c in self.calls if c[:2]==['xcodebuild','-workspace'])
        self.assertFalse(any(c.startswith('CONFIGURATION_BUILD_DIR=') for c in build))
        self.assertEqual(build[build.index('-derivedDataPath')+1],str(self.work/'derived'))

    def test_device_pipeline_never_signs_or_claims_installability(self):
        _, receipt = self.compile(True)
        self.assertEqual(receipt['kind'],'ios-device-unsigned')
        self.assertFalse(receipt['signatureVerified'])
        self.assertFalse(receipt['physicalDeviceAccepted'])
        self.assertFalse(any(c[0] in ('codesign','security') for c in self.calls))

    def test_source_sha_mismatch_prevents_package_execution(self):
        self.fetched='b'*40
        with self.assertRaises(ValueError): self.compile()
        self.assertFalse(any('prebuild' in c or c[0]=='npm' for c in self.calls))

    def test_revalidation_failure_prevents_artifact_capture(self):
        calls = 0
        def fail():
            nonlocal calls
            calls += 1
            if calls > 1: raise ValueError('source changed')
        with self.assertRaises(ValueError): self.compile(revalidate=fail)
        self.assertFalse((self.work/'artifact').exists())

    def test_wrong_xcode_or_sdk_stops_before_source_fetch(self):
        original = self.command
        for key in ('xcodebuild','xcrun'):
            self.calls=[]
            def invalid(args, **kwargs):
                if args[0] == key: return 'wrong version'
                return original(args,**kwargs)
            with patch.dict(os.environ,{'RUNNER_ENVIRONMENT':'github-hosted'}), \
                 patch('ios_compiler.shutil.disk_usage') as disk:
                disk.return_value.free=MIN_DISK
                with self.assertRaises(ValueError):
                    compile_app(admitted(),self.work,run=invalid,revalidate=lambda:None,system='Darwin')
            self.assertFalse(any('fetch' in c for c in self.calls))

    def test_non_hosted_runner_rejected(self):
        with patch.dict(os.environ,{'RUNNER_ENVIRONMENT':'self-hosted'}), self.assertRaises(ValueError):
            compile_app(admitted(),self.work,run=self.command,revalidate=lambda:None,system='Darwin')
        self.assertFalse(self.calls)

    def test_compilation_failure_cannot_emit_artifact(self):
        original=self.command
        def fail(args,**kwargs):
            if args[:2] == ['xcodebuild','-workspace']: raise ValueError('compiler failed')
            return original(args,**kwargs)
        with patch.dict(os.environ,{'RUNNER_ENVIRONMENT':'github-hosted'}), \
             patch('ios_compiler.shutil.disk_usage') as disk:
            disk.return_value.free=MIN_DISK
            with self.assertRaises(ValueError):
                compile_app(admitted(),self.work,run=fail,revalidate=lambda:None,system='Darwin')
        self.assertFalse((self.work/'artifact').exists())

    def test_minimum_disk_prevents_tools_or_source_execution(self):
        with patch.dict(os.environ, {'RUNNER_ENVIRONMENT':'github-hosted'}), \
             patch('ios_compiler.shutil.disk_usage') as disk:
            disk.return_value.free=MIN_DISK-1
            with self.assertRaises(ValueError):
                compile_app(admitted(),self.work,run=self.command,revalidate=lambda:None,system='Darwin')
        self.assertFalse(self.calls)

    def test_macos_and_explicit_risk_acceptance_required(self):
        compiler_preflight('Darwin',accepted_route=True)
        for system, accept in [('Linux',True),('Darwin',False),('Darwin','true')]:
            with self.assertRaises(ValueError): compiler_preflight(system,accepted_route=accept)

    def test_child_environment_excludes_tokens_and_action_command_channels(self):
        with patch.dict(os.environ,GH_TOKEN='never-inherit',GITHUB_OUTPUT='never-inherit',
                        EXPO_TOKEN='never-inherit',APPLE_PASSWORD='never-inherit'):
            env=environment(self.work,self.work,'/bin')
        for key in ('GH_TOKEN','GITHUB_OUTPUT','GITHUB_ENV','EXPO_TOKEN','APPLE_PASSWORD'):
            self.assertNotIn(key,env)
        self.assertEqual(env['TNYX_APP_VARIANT'],'qa')

    def test_isolated_cli_plan_is_runnable_without_macos_or_credentials(self):
        path=self.work/'admission.json'; path.write_text(json.dumps(admitted()))
        result=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).with_name('ios-build.py')),
            'plan','--admission',str(path)],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)['compilerIsolation'],'disposable-hosted-job')

    def test_generated_workspace_and_scheme_discovery(self):
        p=self.work/'ActualApp.xcworkspace';p.mkdir()
        self.assertEqual(select_workspace(self.work),p)
        self.assertEqual(select_scheme({'workspace':{'schemes':['ActualApp']}},p),'ActualApp')
        (self.work/'Other.xcworkspace').mkdir()
        with self.assertRaises(ValueError): select_workspace(self.work)
        with self.assertRaises(ValueError): select_scheme({},p)

    def test_framework_platform_is_inspected_as_data(self):
        app=self.work/'App.app';self.app(app)
        archive=self.work/'app.zip';package_app(app,archive)
        self.assertFalse(inspect_app_archive(archive,'simulator',allow_frameworks=True)['signatureVerified'])
        (app/'Frameworks/hermes.framework/hermes').write_bytes(macho('device',True))
        archive.unlink();package_app(app,archive)
        with self.assertRaises(ValueError): inspect_app_archive(archive,'simulator',allow_frameworks=True)

    @unittest.skipIf(os.name == 'nt', 'POSIX process groups exercised in Linux suite')
    def test_command_timeout_terminates_process_group_and_keeps_log_bounded(self):
        runner=Commands(environment(self.work,self.work,os.environ['PATH']),self.work/'logs')
        with self.assertRaises(ValueError):
            runner([sys.executable,'-c','import time;time.sleep(10)'],cwd=self.work,timeout=.1)
        self.assertTrue((self.work/'logs/01.log').is_file())

    @unittest.skipIf(os.name == 'nt', 'POSIX process groups exercised in Linux suite')
    def test_build_output_is_captured_not_streamed(self):
        runner=Commands(environment(self.work,self.work,os.environ['PATH']),self.work/'logs')
        output=runner([sys.executable,'-c','print("::warning::untrusted fixture")'],cwd=self.work,capture=True)
        self.assertEqual(output,'::warning::untrusted fixture')
        self.assertIn('::warning::', (self.work/'logs/01.log').read_text())


if __name__ == '__main__': unittest.main()
