"""Actual Linux process lifecycle through the protected operation boundary."""

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import uuid
import signal
import time
from datetime import timedelta
from owner_authorization import (
    OwnerAuthorizationAdapter, reviewed_inputs_digest, reviewed_grant_digest)
from watchdog import WatchdogError
from production_entrypoint import monitored_watchdog

from process_runtime import ProcessRuntime
from protected_install import ProtectedInstallation
from production_entrypoint import (
    EntrypointError, ProductionEntrypoint, load_control_config)
from trust_ledger import TrustLedger, LedgerError
from trusted_admission_test import NOW, grant, inputs, selection
from trusted_controller import TrustedController


@unittest.skipUnless(os.name == 'posix' and os.geteuid() == 0
                     and Path('/proc').is_dir(), 'Root Linux process proof required')
class EntrypointTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        os.chmod(self.root, 0o700)
        self.source = self.root / 'reviewed'
        self.source.mkdir(mode=0o700)
        data = b'print("synthetic protected release")\n'
        (self.source / 'control.py').write_bytes(data)
        os.chmod(self.source / 'control.py', 0o600)
        self.install_root = self.root / 'install'
        self.install_root.mkdir(mode=0o700)
        self.install = ProtectedInstallation(source=self.source,
            install_root=self.install_root,
            expected={'control.py': hashlib.sha256(data).hexdigest()})
        self.install.install()
        self.ledger = TrustLedger(self.root / 'protected')
        self.actual = inputs()
        self.record = grant(self.actual)
        self.record.update(reviewer='github-user-id:8', reviewEvidence='github-review-id:99')
        digest = reviewed_inputs_digest(self.actual)
        grant_digest = reviewed_grant_digest(self.record)
        self.decision = dict(decisionId=uuid.uuid4().hex, runId=10, runAttempt=1,
            grantId=self.record['grantId'], approvedInputsSha256=digest,
            approvedGrantSha256=grant_digest, reviewId=99, approvedOperation='codespaces_live')
        self.run_record = dict(repositoryId=1496080772, workflowId=5, headSha='a'*40,
            event='workflow_dispatch', actorId=7, runId=10, attempt=1,
            status='in_progress', approvedInputsSha256=digest,
            approvedGrantSha256=grant_digest, grantId=self.record['grantId'],
            approvedOperation='codespaces_live')
        self.review = dict(id=99, repositoryId=1496080772, pr=3, head='a'*40,
            inputsSha256=digest, reviewerId=8, blockingFindings=0, status='approved')
        self.adapter = OwnerAuthorizationAdapter(owner_id=7, trusted_workflow_id=5,
            control_sha='a'*40, authenticated_run=lambda *_: self.run_record,
            authenticated_review=lambda *_: self.review)
        self.backend = ProcessRuntime(self.ledger.directory,
            [sys.executable, '-I', '-B', '-c', 'import time;time.sleep(120)'],
            grace_seconds=.2, kill_seconds=1, worker_uid=1000)
        self.now = NOW
        self.controller = TrustedController('synthetic-space', self.ledger,
            lambda: self.actual, self.backend, lambda: self.now,
            lock_directory=self.ledger.directory,
            supervisor=type('SyntheticSupervisor', (),
                {'require_ready': lambda _self: True})())
        self.config_path = self.root / 'control.json'
        self.config = dict(repositoryId=1496080772, codespaceId=123,
            workspace='synthetic-space', installDigest=self.install.digest,
            stateDirectory=str(self.ledger.directory), liveEnabled=True)
        self.save_config()

    def tearDown(self):
        try:
            self.backend.contain_all()
        except Exception:
            pass

    def save_config(self):
        self.config_path.write_text(json.dumps(self.config))
        os.chmod(self.config_path, 0o600)

    def entrypoint(self, authorize=None):
        return ProductionEntrypoint(config=load_control_config(self.config_path),
            installation=self.install, ledger=self.ledger,
            controller=self.controller, authorize=authorize or self.adapter)

    def test_live_refresh_revocation_and_actual_process_cleanup(self):
        entry = self.entrypoint()
        self.assertEqual(entry.execute('issue', {'grant': self.record,
            'decision': self.decision})['status'], 'ISSUED')
        request = {'selected': selection(self.actual),
                   'grantId': self.record['grantId'], 'expectedGeneration': None}
        running = entry.execute('live', request)
        self.assertEqual(running['status'], 'RUNNING')
        self.assertTrue(self.backend.exists(running['generation'], request['selected']))
        refreshed = dict(request, expectedGeneration=running['generation'])
        self.assertEqual(entry.execute('refresh', refreshed)['status'], 'RUNNING')
        self.ledger.revoke(self.record['grantId'])
        self.assertEqual(entry.execute('watchdog')['status'], 'STOPPED')
        self.assertFalse(self.backend.exists(running['generation'], request['selected']))

    def test_invalid_owner_and_disabled_live(self):
        with self.assertRaises(EntrypointError):
            self.entrypoint(authorize=lambda _grant, _decision: False).execute(
                'issue', {'grant': self.record,
                          'decision': {'decisionId': uuid.uuid4().hex}})
        self.run_record['actorId'] = 9
        with self.assertRaises(EntrypointError):
            self.entrypoint().execute('issue', {'grant': self.record, 'decision': self.decision})
        self.config['liveEnabled'] = False
        self.save_config()
        entry = self.entrypoint()
        with self.assertRaisesRegex(EntrypointError, 'disabled'):
            entry.execute('live', {'selected': selection(self.actual),
                'grantId': self.record['grantId'], 'expectedGeneration': None})
        self.assertEqual(entry.execute('stop')['status'], 'STOPPED')

    def start_worker(self):
        entry = self.entrypoint()
        entry.execute('issue', {'grant': self.record, 'decision': self.decision})
        running = entry.execute('live', dict(selected=selection(self.actual),
            grantId=self.record['grantId'], expectedGeneration=None))
        generation = running['generation']
        worker = self.backend._children[generation]
        status = Path('/proc') / str(worker.pid) / 'status'
        self.assertIn('Uid:\t1000\t1000', status.read_text())
        return entry, generation, worker

    def test_hung_worker_is_forcibly_terminated(self):
        entry, generation, worker = self.start_worker()
        os.kill(worker.pid, signal.SIGSTOP)
        os.waitpid(worker.pid, os.WUNTRACED)
        self.assertEqual(entry.execute('watchdog')['status'], 'STOPPED')
        self.assertEqual(worker.wait(timeout=3), -signal.SIGKILL)
        self.assertFalse(self.backend.exists(generation, selection(self.actual)))

    def test_controller_crash_then_restart_never_adopts_worker(self):
        pid = os.fork()
        if pid == 0:
            try:
                self.start_worker()
                os.kill(os.getpid(), signal.SIGKILL)
            except BaseException:
                os._exit(1)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), -signal.SIGKILL)
        state = self.ledger.session('synthetic-space')[1]
        self.assertTrue(self.backend.exists(state['generation'], selection(self.actual)))
        self.assertEqual(self.entrypoint().execute('recover')['status'], 'STOPPED')
        self.assertFalse(self.backend.exists(state['generation'], selection(self.actual)))

    def test_expiry_and_unavailable_capability(self):
        entry, generation, worker = self.start_worker()
        self.now += timedelta(hours=2)
        self.assertEqual(entry.execute('watchdog')['status'], 'STOPPED')
        self.assertIsNotNone(worker.poll())
        self.controller.supervisor = None
        with self.assertRaises(EntrypointError):
            entry.execute('preflight')

    def test_monitor_contains_worker_after_active_watchdog_hang(self):
        entry, generation, worker = self.start_worker()
        # Freeze the actual poller after one successful heartbeat.
        monitor = os.fork()
        if monitor == 0:
            try:
                monitored_watchdog(entry, 'e'*64, silence=6, poll_seconds=3,
                                   tick_timeout_seconds=1.5, heartbeat_timeout_seconds=.75)
            except WatchdogError:
                os._exit(0)
            except BaseException:
                os._exit(2)
            os._exit(3)
        try:
            deadline = time.monotonic() + 5
            while True:
                try:
                    if self.ledger.read_watchdog_heartbeat().get('containerId') == 'e'*64:
                        break
                except LedgerError:
                    pass
                if time.monotonic() > deadline:
                    self.fail('No watchdog progress')
                time.sleep(.05)
            time.sleep(7)
            self.assertIsNone(worker.poll())
            self.assertEqual(os.waitpid(monitor, os.WNOHANG), (0, 0))
            children = [int(path.parent.name) for path in Path('/proc').glob('[0-9]*/status')
                        if path.exists() and f'PPid:\t{monitor}\n' in path.read_text()]
            self.assertEqual(len(children), 1)
            os.kill(children[0], signal.SIGSTOP)
            deadline = time.monotonic() + 14
            while time.monotonic() < deadline:
                pid, status = os.waitpid(monitor, os.WNOHANG)
                if pid:
                    monitor = None
                    self.assertEqual(os.waitstatus_to_exitcode(status), 0)
                    break
                time.sleep(.1)
            self.assertIsNone(monitor)
            self.assertIsNotNone(worker.poll())
            self.assertFalse(self.backend.exists(generation, selection(self.actual)))
            self.assertEqual(self.ledger.session('synthetic-space')[1]['state'], 'STOPPED')
        finally:
            if monitor:
                os.kill(monitor, signal.SIGKILL)
                os.waitpid(monitor, 0)

    def test_missing_ledger_and_tampered_release_rejected(self):
        self.ledger.path.unlink()
        with self.assertRaises(EntrypointError):
            load_control_config(self.config_path)
        self.ledger = TrustLedger(self.ledger.directory)
        (self.install.current() / 'control.py').write_bytes(b'changed')
        with self.assertRaises(EntrypointError):
            self.entrypoint()


if __name__ == '__main__':
    unittest.main()
