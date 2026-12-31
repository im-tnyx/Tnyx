"""Offline hosted contracts use synthetic IDs, API replies and file fixtures only."""
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import native_contract as contract

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('hosted_qa', ROOT / 'scripts/native/hosted-qa.py')
hosted = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hosted)


def environment():
    return {'GITHUB_REPOSITORY': contract.REPOSITORY, 'GITHUB_REPOSITORY_ID': str(contract.REPOSITORY_ID),
            'GITHUB_REPOSITORY_OWNER': 'im-tnyx', 'GITHUB_REPOSITORY_OWNER_ID': '271889561',
            'GITHUB_ACTOR': 'im-tnyx', 'GITHUB_ACTOR_ID': '271889561', 'GITHUB_TRIGGERING_ACTOR': 'im-tnyx',
            'GITHUB_EVENT_NAME': 'workflow_dispatch', 'GITHUB_REF': 'refs/heads/main',
            'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_RUN_ID': '123', 'GITHUB_SHA': 'a' * 40,
            'GITHUB_WORKFLOW_SHA': 'a' * 40, 'GITHUB_WORKFLOW_REF': contract.WORKFLOW_REF,
            'QA_PLATFORM': 'android', 'QA_MODE': 'build', 'QA_SOURCE': 'pr',
            'QA_SIGNING': 'ephemeral', 'QA_PR_NUMBER': '3', 'QA_EXPECTED_SHA': 'b' * 40}


def admission():
    return contract.admission(environment(), {'source': 'pr', 'signing': 'ephemeral',
        'head': 'b' * 40, 'base': 'a' * 40, 'prNumber': '3'})


def run_reply():
    return {'id': 123, 'run_attempt': 1, 'repository': {'id': contract.REPOSITORY_ID,
            'full_name': contract.REPOSITORY}, 'head_branch': 'main', 'head_sha': 'a' * 40,
            'event': 'workflow_dispatch', 'path': contract.WORKFLOW_PATH,
            'actor': {'id': 271889561}, 'triggering_actor': {'id': 271889561}}


def artifact_reply():
    return {'id': 456, 'digest': 'sha256:' + 'd' * 64, 'expired': False, 'size_in_bytes': 100,
            'workflow_run': {'id': 123, 'repository_id': contract.REPOSITORY_ID,
                'head_repository_id': contract.REPOSITORY_ID, 'head_branch': 'main', 'head_sha': 'a' * 40}}


def native_receipt(apk):
    digest = contract.digest(apk)
    return {'repository': contract.REPOSITORY, 'repositoryId': contract.REPOSITORY_ID,
            'sourceSha': 'b' * 40, 'sourceMode': 'pr', 'prNumber': '3',
            'orchestratorSha256': 'e' * 64, 'lifecycleControllerSha256': 'f' * 64,
            'sourceArchiveSha256': '1' * 64, 'lockSha256': '2' * 64,
            'unsignedApkSha256': '3' * 64, 'apkSha256': digest,
            'toolchainImageId': 'sha256:' + '4' * 64, 'toolchainManifestDigest': 'sha256:' + '4' * 64,
            'signing': 'isolated-ephemeral', 'buildMode': 'android-debug-qa',
            'untrustedExecution': {'ExitCode': 0, 'OOMKilled': False},
            'status': 'verified', 'finalAcceptance': 'accepted', 'primaryOutcome': 'completed',
            'lifecycle': {'verified': True, 'unresolved': [], 'journalErrors': [], 'interruptions': [],
                'resources': [{'eligible': True, 'absence': 'verified-absent'}]},
            'inspection': {'apkSha256': digest, 'sourceSha': 'b' * 40, 'source': 'pr', 'prNumber': '3',
                'applicationId': 'dev.tnyx.preview', 'certificateSha256': '5' * 64, 'deviceAccepted': False}}


HASHES = {'scripts/native/isolated-qa.py': 'e' * 64, 'scripts/native/docker_lifecycle.py': 'f' * 64}


class AdmissionTests(unittest.TestCase):
    def test_checkout_accepts_both_canonical_https_spellings(self):
        env = environment()
        origin = 'https://github.com/im-tnyx/Tnyx'
        for url in (origin, origin + '.git'):
            with self.subTest(url=url), patch.object(hosted, 'run', side_effect=[
                    env['GITHUB_SHA'].encode(), url.encode(), b'']):
                self.assertEqual(hosted.trusted_checkout(env)['trustedWorkflowRevision'], env['GITHUB_SHA'])
        for url in (origin + '-other', origin + '.git/other', 'git@github.com:im-tnyx/Tnyx'):
            with self.subTest(url=url), patch.object(hosted, 'run', side_effect=[
                    env['GITHUB_SHA'].encode(), url.encode()]), self.assertRaisesRegex(ValueError, 'origin mismatch'):
                hosted.trusted_checkout(env)

    def test_exact_dispatch_and_source_admission(self):
        self.assertEqual(admission()['head'], 'b' * 40)
        env = environment()
        for key in env:
            if key in ('QA_SOURCE', 'QA_SIGNING', 'QA_PR_NUMBER', 'QA_EXPECTED_SHA'):
                continue
            changed = {**env, key: 'wrong'}
            with self.subTest(key=key), self.assertRaises(ValueError):
                contract.context(changed)

    def test_main_and_pr_signing_modes(self):
        env = {**environment(), 'QA_SOURCE': 'main', 'QA_SIGNING': 'persistent-test', 'QA_PR_NUMBER': ''}
        result = contract.admission(env, {'source': 'main', 'head': 'a' * 40, 'base': 'a' * 40,
                                         'prNumber': '', 'signing': 'persistent-test'})
        self.assertEqual(result['source'], 'main')
        for field, value in [('signing', 'persistent-test'), ('head', 'c' * 40), ('prNumber', 'bad')]:
            selected = {k: admission()[k] for k in ('source', 'head', 'base', 'prNumber', 'signing')}
            selected[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                contract.admission(environment(), selected)

    def test_artifact_api_identity_digest_and_expiry(self):
        valid = artifact_reply()
        contract.validate_artifact(valid, run_reply(), admission(), '456', valid['digest'])
        mutations = [('id', 457), ('digest', 'sha256:' + '0' * 64), ('expired', True),
                     ('size_in_bytes', 0), ('size_in_bytes', contract.MAX_APK + 3 * 1024**2)]
        for key, value in mutations:
            with self.subTest(key=key), self.assertRaises(ValueError):
                contract.validate_artifact({**valid, key: value}, run_reply(), admission(), '456', valid['digest'])
        for key in valid['workflow_run']:
            changed = copy.deepcopy(valid)
            changed['workflow_run'][key] = 'wrong'
            with self.subTest(key=key), self.assertRaises(ValueError):
                contract.validate_artifact(changed, run_reply(), admission(), '456', valid['digest'])

    def test_cross_run_attempt_workflow_and_actor_replays(self):
        valid = run_reply()
        for key in valid:
            changed = {**valid, key: {'id': 1} if isinstance(valid[key], dict) else 'wrong'}
            with self.subTest(key=key), self.assertRaises(ValueError):
                contract.validate_run(changed, admission())

    def test_hosted_capacity_fails_closed(self):
        valid = {'OSType': 'linux', 'Architecture': 'amd64', 'NCPU': 4, 'MemTotal': 16 * 1024**3,
                 'CgroupVersion': '2'}
        hosted.capacity(valid, 15 * 1024**3, 30 * 1024**3, 30 * 1024**3)
        for info, available, workspace, docker in [
            ({**valid, 'MemTotal': 8 * 1024**3}, 7 * 1024**3, 30 * 1024**3, 30 * 1024**3),
            (valid, 13 * 1024**3, 30 * 1024**3, 30 * 1024**3),
            (valid, 15 * 1024**3, 14 * 1024**3, 30 * 1024**3),
            (valid, 15 * 1024**3, 30 * 1024**3, 14 * 1024**3),
            ({**valid, 'OSType': 'windows'}, 15 * 1024**3, 30 * 1024**3, 30 * 1024**3),
        ]:
            with self.assertRaises(ValueError):
                hosted.capacity(info, available, workspace, docker)

    def test_license_stops_before_download_or_docker(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(hosted.os.environ, {}, clear=True), \
                patch.object(hosted, 'run') as execute, self.assertRaisesRegex(ValueError, 'license'):
            hosted.prepare(Path(folder))
        execute.assert_not_called()

    def test_trusted_hosted_cli_works_in_isolated_python(self):
        result = subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'scripts/native/hosted-qa.py'), '--help'],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_non_default_trusted_uid_is_used_by_signer_and_verifier(self):
        with patch.object(hosted.native.os, 'getuid', return_value=1001, create=True), \
                patch.object(hosted.native.os, 'getgid', return_value=1001, create=True):
            self.assertEqual(hosted.native.trusted_user(), '1001:1001')
            calls = []
            class Life:
                def run(self, role, *args, **kwargs):
                    calls.append((role, args))
                    if role == 'signer':
                        return subprocess.CompletedProcess([], 0, ('5' * 64).encode())
                    return subprocess.CompletedProcess([], 0, json.dumps({
                        'apkSha256': '6' * 64, 'certificateSha256': '5' * 64}).encode())
            with patch.object(hosted.native, 'sha256', return_value='6' * 64):
                hosted.native.sign_and_verify('image', Path('/input.apk'), Path('/output'), 'b' * 40,
                                              lifecycle=Life(), source_mode='main', pr_number='')
            self.assertEqual([args[args.index('--user') + 1] for _, args in calls], ['1001:1001'] * 2)
            self.assertIn('QA_SOURCE=main', calls[1][1])
            self.assertIn('QA_PR_NUMBER=', calls[1][1])

    def test_api_child_does_not_inherit_signing_secrets(self):
        env = {**environment(), 'PATH': 'synthetic-path', 'GH_TOKEN': 'read-only-synthetic',
               'ANDROID_KEYSTORE_PASSWORD': 'synthetic', 'GITHUB_OUTPUT': 'synthetic-output'}
        with patch.dict(hosted.os.environ, env, clear=True), patch.object(hosted, 'run', return_value=b'{}') as execute:
            hosted.api('actions/runs/123')
        passed = execute.call_args.kwargs['env']
        self.assertEqual(passed['GH_TOKEN'], 'read-only-synthetic')
        self.assertNotIn('ANDROID_KEYSTORE_PASSWORD', passed)
        self.assertNotIn('GITHUB_OUTPUT', passed)

    def test_native_child_captures_workflow_commands(self):
        result = hosted.run(sys.executable, '-I', '-B', '-c',
                            "print('::error::synthetic-attacker-output')")
        self.assertIn(b'::error::synthetic-attacker-output', result)
        # run() returns captured bytes and never streams them to the Actions console.


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.apk = self.root / 'fixture.apk'
        self.apk.write_bytes(b'PK\x03\x04synthetic-only')
        self.receipt = native_receipt(self.apk)
        self.bundle = self.root / 'bundle'
        self.receipt_hash = contract.write_bundle(self.bundle, self.apk, self.receipt, admission(), HASHES)

    def test_exact_trusted_bundle_round_trip(self):
        result = contract.verify_bundle(self.bundle, admission(), self.receipt_hash, HASHES)
        self.assertEqual(result['native'], self.receipt)

    def test_receipt_binding_and_forged_metadata(self):
        for name in ('build-info.json', 'SHA256SUMS', 'TNYX-debug.apk', 'provenance.json'):
            path = self.bundle / name
            original = path.read_bytes()
            path.write_bytes(b'forged')
            with self.subTest(name=name), self.assertRaises((ValueError, json.JSONDecodeError)):
                contract.verify_bundle(self.bundle, admission(), self.receipt_hash, HASHES)
            path.write_bytes(original)
        with self.assertRaises(ValueError):
            contract.verify_bundle(self.bundle, admission(), '0' * 64, HASHES)
        with self.assertRaises(ValueError):
            contract.verify_bundle(self.bundle, {**admission(), 'runAttempt': '2'}, self.receipt_hash, HASHES)

    def test_source_lock_image_executor_and_cleanup_failures(self):
        for key, value in [('sourceSha', 'c' * 40), ('lockSha256', 'bad'),
                           ('sourceArchiveSha256', 'bad'), ('toolchainImageId', 'sha256:' + '0' * 64),
                           ('orchestratorSha256', '0' * 64), ('status', 'failed'),
                           ('finalAcceptance', 'pending')]:
            changed = {**self.receipt, key: value}
            with self.subTest(key=key), self.assertRaises(ValueError):
                contract.validate_native(changed, admission(), HASHES)
        changed = copy.deepcopy(self.receipt)
        changed['lifecycle']['resources'][0]['absence'] = 'unknown'
        with self.assertRaises(ValueError):
            contract.validate_native(changed, admission(), HASHES)

    def test_certificate_or_independent_verification_mismatch(self):
        for key, value in [('certificateSha256', 'bad'), ('apkSha256', '0' * 64),
                           ('source', 'main'), ('applicationId', 'com.production')]:
            changed = copy.deepcopy(self.receipt)
            changed['inspection'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                contract.validate_native(changed, admission(), HASHES)

    def test_extra_file_and_symlink_rejection(self):
        extra = self.bundle / 'unexpected'
        extra.write_bytes(b'synthetic')
        with self.assertRaises(ValueError):
            contract.verify_bundle(self.bundle, admission(), self.receipt_hash, HASHES)
        extra.unlink()
        # Mock file metadata keeps this check portable on Windows without symlink privilege.
        original = Path.lstat
        def metadata(path, *args, **kwargs):
            result = original(path, *args, **kwargs)
            if path.name == 'TNYX-debug.apk':
                return type('Info', (), {'st_mode': stat.S_IFLNK, 'st_nlink': 1, 'st_size': 20})()
            return result
        with patch.object(Path, 'lstat', metadata), self.assertRaises(ValueError):
            contract.verify_bundle(self.bundle, admission(), self.receipt_hash, HASHES)

    def archive(self, entries=None):
        path = self.root / ('artifact-' + str(len(list(self.root.iterdir()))) + '.zip')
        with zipfile.ZipFile(path, 'w') as archive:
            for name in sorted(contract.INVENTORY):
                archive.writestr(name, (self.bundle / name).read_bytes())
            for name, contents in entries or []:
                archive.writestr(name, contents)
        return path

    def test_service_archive_bytes_bound_before_extraction(self):
        archive = self.archive()
        target = self.root / 'extracted'
        contract.extract_artifact(archive, target, 'sha256:' + contract.digest(archive))
        contract.verify_bundle(target, admission(), self.receipt_hash, HASHES)
        with self.assertRaisesRegex(ValueError, 'digest'):
            contract.extract_artifact(archive, self.root / 'wrong', 'sha256:' + '0' * 64)
        self.assertFalse((self.root / 'wrong').exists())

    def test_zip_traversal_duplicate_and_unexpected_inventory(self):
        for extra in ('../outside', '/absolute', 'folder/file', 'TNYX-debug.apk'):
            archive = self.archive([(extra, b'synthetic')])
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                contract.extract_artifact(archive, self.root / 'invalid', 'sha256:' + contract.digest(archive))

    def test_zip_symlink_type_and_bounded_entry(self):
        for mode in (stat.S_IFLNK | 0o777, stat.S_IFIFO | 0o600):
            path = self.root / f'unsafe-{mode}.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                for name in sorted(contract.INVENTORY):
                    entry = zipfile.ZipInfo(name)
                    entry.create_system = 3
                    entry.external_attr = (mode if name == 'TNYX-debug.apk' else stat.S_IFREG | 0o644) << 16
                    archive.writestr(entry, b'synthetic')
            with self.assertRaises(ValueError):
                contract.extract_artifact(path, self.root / 'invalid', 'sha256:' + contract.digest(path))

    def test_persistent_final_has_separate_signer_identity_and_cleanup(self):
        env = {**environment(), 'QA_SOURCE': 'main', 'QA_SIGNING': 'persistent-test',
               'QA_PR_NUMBER': '', 'GITHUB_SHA': 'b' * 40, 'GITHUB_WORKFLOW_SHA': 'b' * 40}
        admitted = contract.admission(env, {'source': 'main', 'signing': 'persistent-test',
                                         'head': 'b' * 40, 'base': 'b' * 40, 'prNumber': ''})
        receipt = copy.deepcopy(self.receipt)
        receipt.update(sourceMode='main', prNumber='', trustedScriptSha256={'reviewed-script': '7' * 64})
        receipt['inspection'].update(source='main', prNumber='')
        output = self.root / 'persistent'
        contract.write_bundle(output, self.apk, receipt, admitted, HASHES)
        apk = output / 'TNYX-debug.apk'
        apk.write_bytes(b'PK\x03\x04synthetic-resigned-only')
        final_hash = contract.digest(apk)
        cert = '8' * 64
        inspection = {**receipt['inspection'], 'apkSha256': final_hash, 'certificateSha256': cert}
        signer = {k: copy.deepcopy(receipt[k]) for k in ('status', 'finalAcceptance', 'primaryOutcome', 'lifecycle')}
        signer.update(admission=admitted, signing='persistent-test', inputApkSha256=receipt['apkSha256'],
                      signerToolchainImageId='sha256:' + '9' * 64, signerManifestDigest='sha256:' + '9' * 64,
                      signerTrustedScriptSha256=receipt['trustedScriptSha256'], inspection=inspection)
        provenance = json.loads((output / 'provenance.json').read_text())
        provenance.update(artifactKind='final-qa', persistentSigning=signer, finalApkSha256=final_hash)
        (output / 'provenance.json').write_text(json.dumps(provenance))
        (output / 'build-info.json').write_text(json.dumps(inspection))
        (output / 'SHA256SUMS').write_text(final_hash + '  TNYX-debug.apk\n')
        receipt_hash = contract.digest(output / 'provenance.json')
        contract.verify_final_bundle(output, admitted, receipt_hash, HASHES, cert)
        with self.assertRaisesRegex(ValueError, 'certificate'):
            contract.verify_final_bundle(output, admitted, receipt_hash, HASHES, '0' * 64)
        provenance['persistentSigning']['lifecycle']['verified'] = False
        (output / 'provenance.json').write_text(json.dumps(provenance))
        with self.assertRaisesRegex(ValueError, 'cleanup'):
            contract.verify_final_bundle(output, admitted, contract.digest(output / 'provenance.json'), HASHES, cert)


if __name__ == '__main__':
    unittest.main()
