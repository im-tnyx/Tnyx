"""Compiler orchestration fixtures. These never execute CocoaPods or Xcode."""
import io
import importlib.util
from contextlib import redirect_stderr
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

cli_spec = importlib.util.spec_from_file_location('ios_build_diagnostics',
    Path(__file__).with_name('ios-build.py'))
cli_diagnostics = importlib.util.module_from_spec(cli_spec)
cli_spec.loader.exec_module(cli_diagnostics)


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
        if args[:3] == ['xcrun','simctl','io']:
            Path(args[-1]).write_bytes(b'\x89PNG\r\n\x1a\nfixture')
            return ''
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
        if args[:3] == ['xcrun','simctl','io']:
            Path(args[-1]).write_bytes(b'\x89PNG\r\n\x1a\nfixture')
        if args[:2] == ['/bin/ps','-p']:
            return '/tmp/TNYXPreview.app/TNYXPreview'
        return ''

    def compile(self, device=False, revalidate=lambda: None, simulator_smoke=False,
                report=lambda stage, **details: None):
        self.target = 'device' if device else 'simulator'
        with patch.dict(os.environ, {'RUNNER_ENVIRONMENT':'github-hosted'}), \
             patch('ios_compiler.platform.machine', return_value='arm64'), \
             patch('ios_compiler.time.sleep', return_value=None), \
             patch('ios_compiler.shutil.disk_usage') as disk:
            disk.return_value.free = MIN_DISK
            return compile_app(admitted(device), self.work, run=self.command,
                               revalidate=revalidate, system='Darwin',simulator_smoke=simulator_smoke,
                               report=report)

    def test_postbuild_stages_identify_capture_failure_without_success_receipt(self):
        stages=[]
        def report(stage, **details): stages.append(stage)
        original=self.command
        def fail(args, **kwargs):
            result=original(args, **kwargs)
            if args[:2] == ['xcodebuild','-workspace']:
                (self.work/'derived/Build/Products/Release-iphonesimulator/TNYXPreview.app/Expo.plist').unlink()
            return result
        self.command=fail
        with self.assertRaises(FileNotFoundError):
            self.compile(report=report)
        self.assertEqual(stages[-1], 'expo-policy')
        self.assertNotIn('archive-inspection', stages)
        self.assertFalse((self.work/'artifact').exists())

    def test_launch_failure_keeps_inspected_unsigned_candidate_and_fails_acceptance(self):
        original=self.command
        stages=[]
        def smoke(args, **kwargs):
            if args[:4] == ['xcrun','simctl','list','devices']:
                return json.dumps({'devices':{'com.apple.CoreSimulator.SimRuntime.iOS-26-4':[
                    dict(isAvailable=True,name='iPhone Fixture',state='Shutdown',
                         udid='12345678-1234-1234-1234-123456789abc')]}})
            if args[:3] == ['xcrun','simctl','launch']:
                raise ValueError('untrusted simulator output')
            return original(args,**kwargs)
        self.command=smoke
        artifact, receipt=self.compile(simulator_smoke=True,
            report=lambda stage, **details: stages.append(stage))
        self.assertEqual(receipt['simulator']['status'],'FAILED')
        self.assertEqual(receipt['simulator']['stage'],'simulator-launch')
        self.assertFalse(receipt['simulator']['functionalAcceptance'])
        self.assertEqual(receipt['appArchiveSha256'], digest(artifact/'TNYX.app.zip'))
        self.assertTrue((artifact/'compiler-receipt.json').is_file())
        self.assertIn('simulator-launch',stages)
        self.assertTrue(any(c[:3]==['xcrun','simctl','shutdown'] for c in self.calls))

    def test_empty_launch_output_rejected_even_when_command_succeeds(self):
        original=self.command
        def smoke(args, **kwargs):
            if args[:4] == ['xcrun','simctl','list','devices']:
                return json.dumps({'devices':{'com.apple.CoreSimulator.SimRuntime.iOS-26-4':[
                    dict(isAvailable=True,name='iPhone Fixture',state='Shutdown',
                         udid='12345678-1234-1234-1234-123456789abc')]}})
            if args[:3] == ['xcrun','simctl','launch']:
                return ''
            return original(args, **kwargs)
        self.command=smoke
        _, receipt=self.compile(simulator_smoke=True)
        self.assertEqual(receipt['simulator']['status'],'FAILED')
        self.assertEqual(receipt['simulator']['failureReason'],'Simulator launch receipt mismatch')
        self.assertFalse(any(c[0]=='/bin/ps' for c in self.calls))

    def test_launch_pid_without_process_liveness_rejected(self):
        original=self.command
        def smoke(args, **kwargs):
            if args[:4] == ['xcrun','simctl','list','devices']:
                return json.dumps({'devices':{'com.apple.CoreSimulator.SimRuntime.iOS-26-4':[
                    dict(isAvailable=True,name='iPhone Fixture',state='Shutdown',
                         udid='12345678-1234-1234-1234-123456789abc')]}})
            if args[:3] == ['xcrun','simctl','launch']:
                return 'dev.tnyx.preview: 42'
            if args[0]=='/bin/ps':
                return ''
            return original(args, **kwargs)
        self.command=smoke
        _, receipt=self.compile(simulator_smoke=True)
        self.assertEqual(receipt['simulator']['status'],'FAILED')
        self.assertEqual(receipt['simulator']['stage'],'simulator-liveness')
        self.assertEqual(receipt['simulator']['failureReason'],'Simulator process liveness mismatch')

    def test_launch_and_shutdown_failures_both_remain_in_receipt(self):
        original=self.command
        def smoke(args, **kwargs):
            if args[:4] == ['xcrun','simctl','list','devices']:
                return json.dumps({'devices':{'com.apple.CoreSimulator.SimRuntime.iOS-26-4':[
                    dict(isAvailable=True,name='iPhone Fixture',state='Shutdown',
                         udid='12345678-1234-1234-1234-123456789abc')]}})
            if args[:3] in (['xcrun','simctl','launch'],['xcrun','simctl','shutdown']):
                raise ValueError('untrusted simulator output')
            return original(args, **kwargs)
        self.command=smoke
        artifact, receipt=self.compile(simulator_smoke=True)
        self.assertEqual(receipt['simulator']['stage'],'simulator-launch')
        self.assertEqual(receipt['simulator']['shutdown'],
                         {'status':'FAILED','errorCode':'ValueError'})
        self.assertEqual(receipt['appArchiveSha256'], digest(artifact/'TNYX.app.zip'))

    def test_simulator_selection_failure_preserves_inspected_candidate(self):
        original=self.command
        def smoke(args, **kwargs):
            if args[:4] == ['xcrun','simctl','list','devices']:
                raise ValueError('untrusted device output')
            return original(args, **kwargs)
        self.command=smoke
        artifact, receipt=self.compile(simulator_smoke=True)
        self.assertEqual(receipt['simulator']['status'],'FAILED')
        self.assertEqual(receipt['simulator']['stage'],'simulator-selection')
        self.assertEqual(receipt['appArchiveSha256'], digest(artifact/'TNYX.app.zip'))

    def test_diagnostic_inventory_is_bounded_metadata_without_paths_or_contents(self):
        app=self.work/'Actual.app';self.app(app)
        (app/'Frameworks/hermes.framework/nonstandard name').write_bytes(b'synthetic')
        inventory=cli_diagnostics.output_inventory(app=app)
        self.assertEqual(inventory['bundleId'],'expected')
        self.assertEqual(inventory['updatesEnabled'],'expected')
        self.assertGreater(inventory['embeddedJsBytes'],0)
        self.assertNotIn(str(self.work),json.dumps(inventory))
        self.assertNotIn('synthetic',json.dumps(inventory))
        self.assertEqual(cli_diagnostics.error_code(ValueError('secret')),'ValueError')

    def test_cli_preserves_precise_failure_diagnostic_before_cleanup(self):
        admission=self.work/'admission.json';admission.write_text(json.dumps(admitted()))
        output=self.work/'github-output';seen={}
        def reject(candidate, work, **kwargs):
            seen['work']=work
            for name in ('source','derived'):
                (work/name).mkdir()
            kwargs['report']('macho-framework-inspection',
                member='Frameworks/hermes.framework/hermes',fileType='framework',
                magic='cafebabe',architecture='arm64',platform='device')
            raise ValueError('Nested library platform mismatch')
        with patch.object(cli_diagnostics,'compile_app',side_effect=reject), \
             patch.object(cli_diagnostics.platform,'system',return_value='Darwin'), \
             patch.object(cli_diagnostics.subprocess,'check_output',return_value=b'a'*40), \
             patch.dict(os.environ,{'GITHUB_SHA':'a'*40,'RUNNER_TEMP':str(self.work),
                                    'GITHUB_OUTPUT':str(output)}), \
             patch.object(sys,'argv',['ios-build.py','build','--admission',str(admission)]), \
             redirect_stderr(io.StringIO()), self.assertRaises(ValueError):
            cli_diagnostics.main()
        diagnostic=json.loads((seen['work']/'logs/stage-diagnostic.json').read_text())
        self.assertEqual(diagnostic['failure']['stage'],'macho-framework-inspection')
        self.assertEqual(diagnostic['failure']['reason'],'Nested library platform mismatch')
        self.assertEqual(diagnostic['nestedBinary'],{
            'member':'Frameworks/hermes.framework/hermes','fileType':'framework',
            'magic':'cafebabe','architecture':'arm64','platform':'device'})
        self.assertFalse((seen['work']/'source').exists())
        self.assertFalse((seen['work']/'derived').exists())
        self.assertNotIn('artifact_dir=',output.read_text())

    def test_cli_keeps_verified_output_but_exits_failure_on_launch_error(self):
        admission=self.work/'admission.json';admission.write_text(json.dumps(admitted()))
        output=self.work/'github-output'
        def failed_launch(candidate, work, **kwargs):
            artifact=work/'artifact';artifact.mkdir()
            kwargs['report']('simulator-launch')
            return artifact,{'appArchiveSha256':'f'*64,
                             'simulator':{'status':'FAILED','stage':'simulator-launch'}}
        with patch.object(cli_diagnostics,'compile_app',side_effect=failed_launch), \
             patch.object(cli_diagnostics.platform,'system',return_value='Darwin'), \
             patch.object(cli_diagnostics.subprocess,'check_output',return_value=b'a'*40), \
             patch.dict(os.environ,{'GITHUB_SHA':'a'*40,'RUNNER_TEMP':str(self.work),
                                    'GITHUB_OUTPUT':str(output)}), \
             patch.object(sys,'argv',['ios-build.py','build','--admission',str(admission)]), \
             redirect_stderr(io.StringIO()), self.assertRaises(ValueError):
            cli_diagnostics.main()
        self.assertIn('artifact_dir=',output.read_text())
        work=next(self.work.glob('tnyx-ios-*'))
        diagnostic=json.loads((work/'logs/stage-diagnostic.json').read_text())
        self.assertEqual(diagnostic['failure']['stage'],'simulator-launch')
        self.assertEqual(diagnostic['simulatorLaunch'],'FAILED')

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
        self.assertEqual(receipt['simulator']['processLiveness'],'VERIFIED')
        self.assertEqual(receipt['simulator']['pid'],42)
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

    @unittest.skipIf(os.name == 'nt', 'POSIX process groups exercised in Linux suite')
    def test_empty_command_failure_records_exit_code_without_raw_output(self):
        runner=Commands(environment(self.work,self.work,os.environ['PATH']),self.work/'logs')
        with self.assertRaises(ValueError):
            runner([sys.executable,'-c','import sys;sys.exit(7)'],cwd=self.work,capture=True)
        metadata=json.loads((self.work/'logs/01.meta.json').read_text())
        self.assertEqual(metadata['returnCode'],7)
        self.assertEqual(metadata['outputBytes'],0)
        self.assertEqual(metadata['stopReason'],'completed')
        self.assertEqual(runner.last_result,metadata)

    @unittest.skipIf(os.name == 'nt', 'POSIX process groups exercised in Linux suite')
    def test_empty_successful_command_records_zero_exit_code(self):
        runner=Commands(environment(self.work,self.work,os.environ['PATH']),self.work/'logs')
        self.assertEqual(runner([sys.executable,'-c','pass'],cwd=self.work,capture=True),'')
        metadata=json.loads((self.work/'logs/01.meta.json').read_text())
        self.assertEqual(metadata['returnCode'],0)
        self.assertEqual(metadata['outputBytes'],0)

    @unittest.skipIf(os.name == 'nt', 'POSIX process groups exercised in Linux suite')
    def test_spawn_failure_cannot_reuse_previous_command_outcome(self):
        runner=Commands(environment(self.work,self.work,os.environ['PATH']),self.work/'logs')
        runner([sys.executable,'-c','pass'],cwd=self.work)
        with self.assertRaises(FileNotFoundError):
            runner(['/definitely-missing-tnyx-executable'],cwd=self.work)
        metadata=json.loads((self.work/'logs/02.meta.json').read_text())
        self.assertEqual(metadata['index'],2)
        self.assertIsNone(metadata['returnCode'])
        self.assertEqual(metadata['stopReason'],'spawn-error')
        self.assertEqual(runner.last_result,metadata)


if __name__ == '__main__': unittest.main()
