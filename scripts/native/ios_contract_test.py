"""Synthetic local fixtures; no macOS compilation, CMS or signing acceptance."""
from datetime import datetime, timezone
import importlib.util
import io
from pathlib import Path
import plistlib
import stat
import struct
import unittest
import zipfile

from ios_contract import build_plan, compiler_preflight, inspect_app_archive, macho_platforms

spec = importlib.util.spec_from_file_location('sign_ios', Path(__file__).with_name('sign-ios.py'))
signer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(signer)


def admission(device=False):
    return dict(platform='ios', target='device' if device else 'simulator', head='a'*40,
                base='a'*40, trustedWorkflowRevision='a'*40, source='main', prNumber='',
                signing='persistent-test' if device else 'ephemeral', runId='123', runAttempt=1)


def binary(platform=7, cpu=0x100000c):
    return struct.pack('<8I', 0xfeedfacf, cpu, 0, 2, 1, 24, 0, 0) + struct.pack('<6I', 0x32, 24, platform, 0, 0, 0)


class IosContractTests(unittest.TestCase):
    def test_build_plans_are_unsigned_and_not_execution(self):
        for device in (False, True):
            plan = build_plan(admission(device))
            self.assertFalse(plan['executionEnabled'])
            self.assertFalse(plan['otaEnabled'])
            self.assertIn('CODE_SIGNING_ALLOWED=NO', plan['commandsInsideAcceptedCompilerBoundary'][-1])

    def test_plan_rejects_bad_source_and_run(self):
        for key, value in [('head', 'b'*40), ('runAttempt', True), ('source','unknown'),
                           ('trustedWorkflowRevision','b'*40), ('runId','x'), ('signing','production')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                build_plan(dict(admission(), **{key:value}))

    def test_no_macos_host_fallback(self):
        for system in ('Windows', 'Linux', 'Darwin'):
            with self.subTest(system=system), self.assertRaises(ValueError):
                compiler_preflight(system)

    def test_macho_platform_requires_load_command_not_architecture_alone(self):
        self.assertEqual(macho_platforms(binary())['target'], 'simulator')
        self.assertEqual(macho_platforms(binary(2))['target'], 'device')
        for data in (b'', binary(1), binary(2, 0x1000007), binary()[:-1], b'\xca\xfe\xba\xbe'+b'0'*64):
            with self.assertRaises(ValueError):
                macho_platforms(data)

    def archive(self, change=None, extra=None):
        files = {'Payload/TNYX.app/Info.plist': plistlib.dumps(dict(CFBundleIdentifier='dev.tnyx.preview',
                CFBundleExecutable='TNYX', CFBundlePackageType='APPL', EXUpdatesEnabled=False)),
                 'Payload/TNYX.app/TNYX': binary(), 'Payload/TNYX.app/main.jsbundle': b'synthetic JS fixture'}
        if change:
            files.update(change)
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as z:
            for name, value in files.items():
                z.writestr(name, value)
            if extra:
                name, contents = extra
                if isinstance(name, str):
                    # Windows ZipInfo normalizes backslashes at construction.
                    # Set the raw member name explicitly to test hostile ZIPs.
                    info = zipfile.ZipInfo()
                    info.filename = name
                    name = info
                z.writestr(name, contents)
        data.seek(0)
        return data

    def test_simulator_app_inspection_does_not_claim_signature(self):
        result = inspect_app_archive(self.archive(), 'simulator')
        self.assertFalse(result['signatureVerified'])
        self.assertFalse(result['deviceAccepted'])
        with self.assertRaises(ValueError):
            inspect_app_archive(self.archive(), 'device')

    def test_archive_rejects_missing_js_production_ota_and_wrong_platform(self):
        changes = [{'Payload/TNYX.app/main.jsbundle': b''}, {'Payload/TNYX.app/TNYX':binary(2)},
            {'Payload/TNYX.app/Info.plist':plistlib.dumps(dict(CFBundleIdentifier='com.tnyx'))},
            {'Payload/TNYX.app/Info.plist':plistlib.dumps(dict(CFBundleIdentifier='dev.tnyx.preview',
             CFBundleExecutable='TNYX', CFBundlePackageType='APPL', EXUpdatesEnabled=True))}]
        for change in changes:
            with self.assertRaises(ValueError):
                inspect_app_archive(self.archive(change), 'simulator')

    def test_archive_rejects_traversal_duplicate_nested_and_symlink(self):
        for name in ('../outside', '/absolute', 'Payload/TNYX.app/../evil',
                     'Payload/TNYX.app/PlugIns/Extension.appex/file',
                     'Payload/TNYX.app/Frameworks/Unsafe.framework/file',
                     'Payload/TNYX.app/main.jsbundle', 'Payload\\TNYX.app\\evil'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                inspect_app_archive(self.archive(extra=(name,b'x')), 'simulator')
        info = zipfile.ZipInfo('Payload/TNYX.app/link')
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        with self.assertRaises(ValueError):
            inspect_app_archive(self.archive(extra=(info,b'/etc/passwd')), 'simulator')

    def signing_fixture(self):
        team, cert = 'ABCDEFGHIJ', 'c'*64
        profile = dict(UUID='12345678-1234-1234-1234-123456789abc', TeamIdentifier=[team],
            ExpirationDate='2099-01-01T00:00:00Z', ProvisionedDevices=['a'*40],
            DeveloperCertificatesSha256=[cert], Entitlements={'application-identifier':team+'.dev.tnyx.preview',
            'com.apple.developer.team-identifier':team,'get-task-allow':True})
        return dict(admission=admission(True), profile=profile,
            certificate=dict(teamId=team, sha256=cert, notAfter='2099-01-01T00:00:00Z'),
            pins=dict(enabled=True, teamId=team, certificateSha256=cert, profileUuid=profile['UUID']),
            artifact=dict(kind='ios-device-signing-input',sourceSha='a'*40,trustedWorkflowRevision='a'*40,
                runId='123',runAttempt=1,artifactId=123,appArchiveSha256='d'*64,receiptSha256='e'*64,
                artifactServiceDigest='f'*64))

    def test_signing_plan_is_metadata_only_with_cleanup(self):
        plan = signer.signing_plan(**self.signing_fixture(), now=datetime.now(timezone.utc))
        for key in ('executionEnabled','cmsVerified','signatureVerified','artifactServiceAuthenticated','deviceAccepted'):
            self.assertIs(plan[key], False)
        self.assertEqual(len(plan['cleanupFinally']),4)

    def test_signing_rejects_bad_profile(self):
        for key, value in [('TeamIdentifier',['OTHERTEAM1']),('ProvisionsAllDevices',True),
            ('ProvisionedDevices',[]),('DeveloperCertificatesSha256',['0'*64]),
            ('ExpirationDate','2000-01-01T00:00:00Z'),('UUID','invalid')]:
            f = self.signing_fixture()
            f['profile'][key]=value
            with self.subTest(key=key), self.assertRaises(ValueError):
                signer.signing_plan(**f,now=datetime.now(timezone.utc))

    def test_signing_rejects_production_wildcards_and_extra_capabilities(self):
        for key,value in [('application-identifier','ABCDEFGHIJ.com.tnyx'),
            ('keychain-access-groups',['ABCDEFGHIJ.*']),('aps-environment','production'),('get-task-allow',1)]:
            f=self.signing_fixture()
            f['profile']['Entitlements'][key]=value
            with self.subTest(key=key), self.assertRaises(ValueError):
                signer.signing_plan(**f,now=datetime.now(timezone.utc))

    def test_signing_rejects_stale_artifact_simulator_and_disabled_configuration(self):
        for section,key,value in [('artifact','kind','ios-simulator-app'),('artifact','runAttempt',True),
            ('artifact','sourceSha','b'*40),('artifact','artifactId',True),('pins','enabled',False),
            ('certificate','sha256','0'*64),('admission','target','simulator')]:
            f=self.signing_fixture()
            f[section][key]=value
            with self.subTest(section=section,key=key), self.assertRaises(ValueError):
                signer.signing_plan(**f,now=datetime.now(timezone.utc))


if __name__ == '__main__':
    unittest.main()
