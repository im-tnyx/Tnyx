"""Actual isolated launcher trust admission and UID boundary tests."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from launcher_proof import prove

from github_remote import TARGET
from protected_install import MODULES, ProtectedInstallation
from trust_ledger import TrustLedger


@unittest.skipUnless(os.name == 'posix' and os.geteuid() == 0, 'Root Linux launcher proof')
class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.parent = Path(self.temp.name)
        self.root, self.auth = self.parent/'install', self.parent/'owner'
        self.root.mkdir(mode=0o700)
        self.auth.mkdir(mode=0o700)
        self.source = Path(__file__).parent.resolve()
        self.launcher = self.parent/'trusted_launcher.py'
        self.launcher.write_bytes((self.source/'trusted_launcher.py').read_bytes())
        self.launcher.chmod(0o500)
        self.expected = {p: hashlib.sha256((self.source/p).read_bytes()).hexdigest() for p in MODULES}
        self.install = ProtectedInstallation(source=self.source, install_root=self.root, expected=self.expected)
        self.install.install()
        self.ledger = TrustLedger(self.root/'state')
        self.config = dict(repositoryId=1496080772, codespaceId=TARGET[0], workspace=TARGET[1],
            installDigest=self.install.digest, stateDirectory=str(self.ledger.directory), liveEnabled=False)
        self.put(self.root/'control.json', self.config)
        self.put(self.root/'manifest.json', self.expected)
        (self.root/'candidate.tar').write_bytes(b'fixed nonexecuted synthetic artifact')
        (self.root/'candidate.tar').chmod(0o600)
        self.candidate = dict(repositoryId=1496080772, head='a'*40, base='b'*40, candidateSha256='c'*64)
        self.put(self.root/'candidate.json', self.candidate)
        now = datetime.now(timezone.utc)
        self.approval = dict(self.candidate, ownerId=271889561, reviewerId=8,
            artifactSha256=self.sha(self.root/'candidate.tar'), launcherSha256=self.sha(self.launcher),
            releaseDigest=self.install.digest, configSha256=self.sha(self.root/'control.json'),
            issuedAt=(now-timedelta(seconds=1)).isoformat(),
            expiresAt=(now+timedelta(minutes=19)).isoformat(), revoked=False,
            operations=['recover','stop','synthetic-proof'], codespaceId=TARGET[0], workspace=TARGET[1])
        self.put(self.auth/'authorization.json', self.approval)

    @staticmethod
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    @staticmethod
    def put(path, value):
        path.write_text(json.dumps(value))
        path.chmod(0o600)

    def invoke(self, operation, success=True):
        result = subprocess.run([sys.executable, '-ISB', str(self.launcher), str(self.root),
            str(self.auth), operation], cwd='/', env={'PATH':'/usr/bin:/bin','HOME':'/nonexistent'},
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0 if success else 1, result.stdout+result.stderr)
        self.assertEqual(result.stderr, '')
        body = json.loads(result.stdout)
        if not success:
            self.assertEqual(body, {'status':'DENIED'})
        return body

    def test_recovery_idempotent_stop_and_fixed_proof(self):
        self.assertEqual(self.invoke('recover')['status'], 'STOPPED')
        self.assertEqual(self.invoke('stop')['status'], 'STOPPED')
        self.assertEqual(self.invoke('stop')['status'], 'STOPPED')
        self.assertEqual(self.invoke('synthetic-proof'), dict(operation='synthetic-proof', status='PASS',
            worker='TERMINATED', supervision='LOCAL_PROCESS_ONLY'))
        self.assertEqual(self.ledger.session(TARGET[1])[1]['state'], 'STOPPED')

    def test_missing_supervision_and_watchdog_start_failure(self):
        self.approval['operations'].append('health')
        self.put(self.auth/'authorization.json', self.approval)
        self.invoke('health',False)
        proof_dir = self.parent/'failed-proof'
        proof_dir.mkdir(mode=0o700)
        with patch('launcher_proof.tempfile.mkdtemp', return_value=str(proof_dir)):
            with patch('launcher_proof.WatchdogService.run_forever', side_effect=RuntimeError('crash')):
                with self.assertRaises(RuntimeError):
                    prove(self.install, self.config, self.approval, lambda: True)
        self.assertTrue((proof_dir/'state'/'live-trust.sqlite3').exists())
        self.assertFalse(list((proof_dir/'state').glob('process-*.json')))

    def test_oversize_artifact_is_denied_before_hashing(self):
        with (self.root/'candidate.tar').open('wb') as stream:
            stream.truncate(268435457)
        self.invoke('recover',False)

    def test_invalid_launcher_provenance(self):
        self.approval['launcherSha256']='f'*64
        self.put(self.auth/'authorization.json',self.approval)
        self.invoke('recover',False)

    def test_explicit_solo_owner_disabled_policy(self):
        self.approval.pop('reviewerId')
        self.approval.update(policyVersion='solo-owner-v2',ownerDecisionId='d'*32,advisorySha256='e'*64)
        self.put(self.auth/'authorization.json',self.approval)
        self.assertEqual(self.invoke('recover')['status'],'STOPPED')
        self.invoke('live',False)
        self.approval['ownerDecisionId']=''
        self.put(self.auth/'authorization.json',self.approval)
        self.invoke('recover',False)

    def test_tampered_release_never_executes(self):
        marker=self.root/'executed'
        (self.install.current()/'production_entrypoint.py').write_text(
            'from pathlib import Path; Path('+repr(str(marker))+').touch()')
        self.invoke('recover',False)
        self.assertFalse(marker.exists())

    def test_wrong_repository_and_source(self):
        for field,value in [('repositoryId',7),('head','d'*40),('candidateSha256','f'*64),
                            ('artifactSha256','f'*64),('releaseDigest','f'*64)]:
            with self.subTest(field=field):
                original=self.approval[field]
                self.approval[field]=value
                self.put(self.auth/'authorization.json',self.approval)
                self.invoke('recover',False)
                self.approval[field]=original

    def test_missing_owner_unauthorized_and_hosted_activation(self):
        for operation in ('live','issue','refresh','serve-watchdog','shell'):
            self.invoke(operation,False)
        (self.auth/'authorization.json').unlink()
        self.invoke('recover',False)

    def test_expired_revoked_and_wrong_owner(self):
        for field,value in [('expiresAt','2000-01-01T00:00:00+00:00'),('revoked',True),
                            ('ownerId',7),('reviewerId',271889561)]:
            original=self.approval[field]
            self.approval[field]=value
            self.put(self.auth/'authorization.json',self.approval)
            self.invoke('recover',False)
            self.approval[field]=original

    def test_configuration_cannot_enable_live_or_execute(self):
        for changes in ({'liveEnabled':True},{'repositoryId':1496080772.0},
                        {'codespaceId':float(TARGET[0])},{'extra':'executable.py'}):
            config=dict(self.config,**changes)
            self.put(self.root/'control.json',config)
            self.approval['configSha256']=self.sha(self.root/'control.json')
            self.put(self.auth/'authorization.json',self.approval)
            self.invoke('recover',False)

    def test_untrusted_receipt_and_duplicate_config(self):
        (self.auth/'authorization.json').chmod(0o666)
        self.invoke('recover',False)
        self.put(self.auth/'authorization.json',self.approval)
        (self.root/'control.json').write_text('{"repositoryId":1,"repositoryId":2}')
        self.invoke('recover',False)

    def test_worker_cannot_read_or_write_authority(self):
        for path in (self.auth/'authorization.json',self.root/'control.json',self.launcher):
            for expression in ('read_bytes()', "write_bytes(b'bad')"):
                result=subprocess.run([sys.executable,'-ISB','-c',
                    'from pathlib import Path;Path('+repr(str(path))+').'+expression],
                    user=1000,group=1000,extra_groups=[],capture_output=True,text=True,timeout=10)
                self.assertNotEqual(result.returncode,0)
                self.assertIn('PermissionError',result.stderr)

    def test_emergency_stop_remains_after_approval_expires(self):
        self.invoke('recover')
        self.approval['revoked']=True
        self.put(self.auth/'authorization.json',self.approval)
        self.invoke('stop',False)
        result=subprocess.run([sys.executable,'-ISB',str(self.install.current()/'protected_install.py'),
            str(self.root),'stop'],capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)['status'],'STOPPED')

    def test_rollback_requires_matching_independent_approval(self):
        release=self.install.current()
        self.approval['releaseDigest']='f'*64
        self.put(self.auth/'authorization.json',self.approval)
        self.invoke('recover',False)
        self.approval['releaseDigest']=self.install.digest
        self.put(self.auth/'authorization.json',self.approval)
        self.assertEqual(self.invoke('recover')['status'],'STOPPED')
        self.install.remove_pointer(stopped=True)
        self.invoke('recover',False)
        self.install.install()
        self.assertEqual(self.install.current(),release)
