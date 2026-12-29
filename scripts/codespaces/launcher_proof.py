"""Fixed credential-free process proof. No user command, Expo or network input."""
from datetime import datetime, timedelta, timezone
import os
import json
from pathlib import Path
import signal
import sys
import tempfile
import time
import uuid

from owner_authorization import OwnerAuthorizationAdapter, reviewed_inputs_digest, reviewed_grant_digest
from process_runtime import ProcessRuntime, _stat, _members
from production_entrypoint import ProductionEntrypoint
from trust_ledger import TrustLedger, LedgerError
from trusted_admission import REQUIRED_CLOSURE
from trusted_controller import TrustedController
from watchdog import WatchdogService


def prove(installation, config, approval, still_authorized):
    """Receipt admits only this fixed proof. All authorization records below are synthetic."""
    # Retain protected ownership records if any containment cannot be verified.
    tmp = tempfile.mkdtemp(prefix='tnyx-proof-', dir='/tmp')
    try:
        directory = Path(tmp)
        directory.chmod(0o700)
        ledger = TrustLedger(directory / 'state')
        backend = ProcessRuntime(ledger.directory,
            [sys.executable, '-ISB', '-c', 'import time;time.sleep(120)'],
            worker_uid=1000, grace_seconds=.2, kill_seconds=2)
        issued = datetime.now(timezone.utc)
        clock = lambda: issued  # Fixed synthetic ledger clock; wall authority remains real.
        actual = dict(repository='im-tnyx/Tnyx', repositoryId=1496080772, pr=3,
            head=approval['head'], base=approval['base'], tree='c'*40,
            archiveSha256=approval['artifactSha256'], lockSha256='e'*64,
            closure={k: ({k+'/synthetic': 'd'*64} if k in (
                'application', 'manifests', 'lockfiles', 'transitiveDependencies') else {})
                for k in REQUIRED_CLOSURE},
            toolchain={'python': 'synthetic'}, identity={'account': 'none'},
            workerProfile={'profile': 'synthetic-digest'}, codespaceId=123,
            workspace='synthetic-space', platform='android', policyVersion='offline-v1')
        record = dict(version=1, grantId=uuid.uuid4().hex, operation='codespaces_live',
            issuer='authenticated-owner', reviewer='github-user-id:8',
            reviewEvidence='github-review-id:99',
            reviewConclusion=dict(humanReviewed=True, blockingFindings=0,
                                  residualCredentialExposureAccepted=True),
            issuedAt=(issued-timedelta(seconds=1)).isoformat(),
            expiresAt=(issued+timedelta(seconds=90)).isoformat(),
            sessionExpiresAt=(issued+timedelta(seconds=100)).isoformat(),
            revocationEpoch=0, status='ACTIVE', inputs=actual)
        inputs_hash, grant_hash = reviewed_inputs_digest(actual), reviewed_grant_digest(record)
        decision = dict(decisionId=uuid.uuid4().hex, runId=10, runAttempt=1,
            grantId=record['grantId'], approvedInputsSha256=inputs_hash,
            approvedGrantSha256=grant_hash, reviewId=99, approvedOperation='codespaces_live')
        run = dict(repositoryId=1496080772, workflowId=5, headSha='a'*40,
            event='workflow_dispatch', actorId=7, runId=10, attempt=1,
            status='in_progress', approvedInputsSha256=inputs_hash,
            approvedGrantSha256=grant_hash, grantId=record['grantId'],
            approvedOperation='codespaces_live')
        review = dict(id=99, repositoryId=1496080772, pr=3, head=actual['head'],
            inputsSha256=inputs_hash, reviewerId=8, blockingFindings=0, status='approved')
        owner = OwnerAuthorizationAdapter(owner_id=7, trusted_workflow_id=5,
            control_sha='a'*40, authenticated_run=lambda *_: run, authenticated_review=lambda *_: review)
        controller = TrustedController('synthetic-space', ledger, lambda: actual,
            backend, clock, lock_directory=ledger.directory)
        local_config = dict(config, workspace='synthetic-space', codespaceId=123,
                            stateDirectory=str(ledger.directory), liveEnabled=True)
        parent = os.getpid()
        parent_start = _stat(parent)['start']

        def tick():
            identity = _stat(parent)
            if (identity is None or identity['start'] != parent_start
                    or identity['state'] in ('Z', 'X') or not still_authorized()):
                controller.stop()
                raise RuntimeError('Proof authority ended')
            controller.watchdog_once()

        progress = directory / 'watchdog-progress.json'
        fd = os.open(progress, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)

        def heartbeat(boot):
            ledger.watchdog_heartbeat(boot, clock(), 'f'*64)
            pending = directory / 'watchdog-progress.pending'
            fd = os.open(pending, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, 'w') as out:
                json.dump({'boot': boot, 'at': time.monotonic()}, out)
            os.replace(pending, progress)

        service = WatchdogService(tick=tick, contain=backend.contain_all,
            heartbeat=heartbeat,
            poll_seconds=6, tick_timeout_seconds=3, heartbeat_timeout_seconds=1,
            contain_timeout_seconds=3)
        child = os.fork()
        if child == 0:
            os.setsid()
            try:
                service.run_forever()
            except BaseException:
                backend.contain_all()
            os._exit(1)

        class ProcessSupervision:
            # This verifies a real separate process and durable heartbeat.
            # It is never evidence of daemon-managed Docker supervision.
            def require_ready(self):
                child_state = _stat(child)
                if child_state is None or child_state['state'] in ('Z', 'X'):
                    raise RuntimeError('Proof watchdog exited')
                heartbeat = ledger.read_watchdog_heartbeat()
                beat = json.loads(progress.read_text())
                age = time.monotonic()-beat['at']
                if heartbeat['boot'] != beat['boot'] or not 0 <= age <= 10:
                    raise RuntimeError('Proof watchdog heartbeat stale')

        controller.supervisor = ProcessSupervision()
        previous_handler = signal.signal(signal.SIGALRM,
            lambda *_: (_ for _ in ()).throw(TimeoutError('Proof deadline')))
        signal.alarm(45)
        try:
            deadline = time.monotonic()+12
            while True:
                try:
                    controller.supervisor.require_ready()
                    break
                except (KeyError, LedgerError, json.JSONDecodeError):
                    if time.monotonic() >= deadline:
                        raise TimeoutError('Proof watchdog unavailable')
                    time.sleep(.05)
            entry = ProductionEntrypoint(config=local_config, installation=installation,
                                          ledger=ledger, controller=controller, authorize=owner)
            entry.execute('issue', {'grant': record, 'decision': decision})
            selected = {k: actual[k] for k in ('repositoryId','pr','head','base','archiveSha256','lockSha256')}
            request = dict(selected=selected, grantId=record['grantId'], expectedGeneration=None)
            running = entry.execute('live', request)
            request['expectedGeneration'] = running['generation']
            entry.execute('refresh', request)
            ledger.revoke(record['grantId'])
            deadline = time.monotonic()+12
            while (backend.exists(running['generation'], selected)
                   or ledger.session('synthetic-space')[1]['state'] != 'STOPPED'):
                controller.supervisor.require_ready()
                if time.monotonic() >= deadline:
                    raise TimeoutError('Independent revocation containment failed')
                time.sleep(.05)
            if ledger.session('synthetic-space')[1]['state'] != 'STOPPED':
                raise RuntimeError('Independent Stop not durably recorded')
            entry.execute('stop')
            entry.execute('stop')
            if backend.exists(running['generation'], selected) or not still_authorized():
                raise RuntimeError('Proof termination or authority unverified')
            result = {'operation': 'synthetic-proof', 'status': 'PASS',
                    'worker': 'TERMINATED', 'supervision': 'LOCAL_PROCESS_ONLY'}
        finally:
            signal.alarm(12)
            try:
                backend.contain_all()
            finally:
                try:
                    state = _stat(child)
                    if state and state['pgrp'] == child:
                        os.killpg(child, signal.SIGKILL)
                    else:
                        os.kill(child, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                try:
                    deadline = time.monotonic()+3
                    while not os.waitpid(child, os.WNOHANG)[0]:
                        if time.monotonic() >= deadline:
                            raise RuntimeError('Watchdog reap deadline')
                        time.sleep(.02)
                except ChildProcessError:
                    pass
                deadline = time.monotonic()+2
                while _members(child) and time.monotonic() < deadline:
                    time.sleep(.02)
                if _members(child):
                    raise RuntimeError('Proof watchdog group cleanup unverified')
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous_handler)
        import shutil
        shutil.rmtree(directory)
        return result
    except BaseException:
        # Root-only /tmp/tnyx-proof-* records remain for the trusted operator.
        raise
