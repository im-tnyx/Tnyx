"""Credential-free Linux fixtures for the trusted controller and worker adapter."""

import copy
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
import uuid
from unittest.mock import patch

from expo_worker import ExpoDockerWorker, WorkerError, expo_command
from owner_authorization import OwnerAuthorizationAdapter, reviewed_grant_digest, reviewed_inputs_digest
from trust_ledger import LedgerError, TrustLedger
from trusted_admission_test import NOW, grant, inputs, selection
from trusted_controller import ControllerError, TrustedController
from trusted_source import SourceError, TrustedSourceProbe


class Backend:
    def __init__(self):
        self.resources = {}
        self.stop_failure = False
        self.on_start = None

    def start(self, generation, selected):
        self.resources[generation] = dict(selected)
        if self.on_start:
            self.on_start()

    def matches_probe(self, probe, actual):
        return actual['workspace'] == 'synthetic-space'

    def healthy(self, generation, selected):
        return self.resources.get(generation) == selected

    def identity(self, generation, selected):
        if generation not in self.resources:
            raise ControllerError('Synthetic worker missing')
        return 'synthetic:' + generation

    def exists(self, generation, selected):
        return generation in self.resources

    def stop(self, generation, selected):
        if self.stop_failure:
            raise ControllerError('Synthetic teardown failed')
        self.resources.pop(generation, None)


@unittest.skipUnless(os.name == 'posix', 'Protected ledger needs POSIX ownership')
class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ledger = TrustLedger(self.root / 'protected')
        self.actual = inputs()
        self.record = grant(self.actual)
        self.now = NOW
        self.backend = Backend()
        self.issue(self.record)
        self.controller = self.new_controller()

    def issue(self, record, authorize=lambda _grant, _decision: True):
        self.ledger.issue(record, {'decisionId': uuid.uuid4().hex}, authorize)

    def new_controller(self):
        return TrustedController('synthetic-space', self.ledger,
                                 lambda: copy.deepcopy(self.actual), self.backend,
                                 lambda: self.now, lock_directory=self.ledger.directory,
                                 supervisor=type('SyntheticSupervisor', (),
                                     {'require_ready': lambda _self: True})())

    def live(self, record=None):
        record = record or self.record
        return self.controller.live(selection(self.actual), record['grantId'])

    def test_durable_one_start_and_healthy_reuse(self):
        state = self.live()
        self.assertEqual(state['state'], 'RUNNING')
        self.assertEqual(self.live()['generation'], state['generation'])
        self.controller.stop()
        self.assertFalse(self.backend.resources)
        restarted = self.new_controller()
        with self.assertRaises(ValueError):
            restarted.live(selection(self.actual), self.record['grantId'])

    def test_missing_and_forged_owner_decision(self):
        unissued = grant(self.actual)
        with self.assertRaisesRegex(ControllerError, 'Missing Owner'):
            self.live(unissued)
        with self.assertRaisesRegex(LedgerError, 'not authenticated'):
            self.issue(unissued, lambda _grant, _decision: False)

    def test_separate_authenticated_observer_reuses_only_exact_running_generation(self):
        active = self.live()
        original_boot = active['boot']
        observer = self.new_controller()
        self.assertNotEqual(observer.boot, original_boot)
        with self.assertRaises(ControllerError):
            observer.live(selection(self.actual), self.record['grantId'], observer=True)
        with self.assertRaises(ControllerError):
            observer.live(selection(self.actual), self.record['grantId'], observer=True,
                          expected_generation='f'*32)
        reused = observer.live(selection(self.actual), self.record['grantId'], observer=True,
                               expected_generation=active['generation'])
        self.assertEqual(reused['generation'], active['generation'])
        self.assertEqual(reused['boot'], original_boot)
        self.assertEqual(len(self.backend.resources), 1)
        observer.stop()
        with self.assertRaises(ControllerError):
            self.new_controller().live(selection(self.actual), self.record['grantId'], observer=True,
                                       expected_generation=active['generation'])
        self.assertFalse(self.backend.resources)

    def test_new_creator_does_not_adopt_prior_process_session(self):
        self.live()
        with self.assertRaisesRegex(ControllerError, 'Explicit Live replacement'):
            self.new_controller().live(selection(self.actual), self.record['grantId'])
        self.assertFalse(self.backend.resources)

    def test_watchdog_allows_bounded_startup_only_while_writer_holds_lock(self):
        watcher = self.new_controller()
        @contextmanager
        def busy():
            raise ControllerError('Controller operation lock unavailable')
            yield
        observed=[]
        def during_start():
            with patch.object(watcher,'_exclusive',busy):
                observed.append(watcher.watchdog_once()['state'])
        self.backend.on_start=during_start
        active=self.live()
        self.assertEqual(observed,['STARTING'])
        self.assertEqual(active['state'],'RUNNING')
        self.assertEqual(len(self.backend.resources),1)

    def test_slow_startup_cannot_commit_after_its_fixed_deadline(self):
        self.backend.on_start=lambda:setattr(self,'now',self.now+timedelta(seconds=121))
        with self.assertRaisesRegex(ControllerError,'Bounded startup lease expired'):self.live()
        self.assertFalse(self.backend.resources)
        self.assertEqual(self.ledger.session('synthetic-space')[1]['state'],'STOPPED')

    def test_real_concurrent_watchdog_does_not_kill_healthy_slow_startup(self):
        ready,release=threading.Event(),threading.Event()
        outcomes=[]
        original=self.backend.healthy
        def slow_health(generation,selected):
            ready.set()
            if not release.wait(18):raise ControllerError('Fixture health wait expired')
            return original(generation,selected)
        self.backend.healthy=slow_health
        def start():
            try:outcomes.append(self.live())
            except BaseException as error:outcomes.append(error)
        thread=threading.Thread(target=start)
        thread.start()
        try:
            self.assertTrue(ready.wait(2))
            self.assertEqual(self.new_controller().watchdog_once()['state'],'STARTING')
        finally:
            release.set();thread.join(4)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(outcomes),1)
        if isinstance(outcomes[0],BaseException):raise outcomes[0]
        self.assertEqual(outcomes[0]['state'],'RUNNING')
        self.assertEqual(len(self.backend.resources),1)

    def test_busy_observation_never_renews_lease_or_skips_revocation(self):
        watcher=self.new_controller()
        watcher.probe=lambda:(_ for _ in ()).throw(AssertionError('Contention must not rehash dependencies'))
        observed=[]
        def during_start():
            before=self.ledger.session('synthetic-space')[1]['leaseUntil']
            observed.append(watcher._observe_starting_writer())
            self.assertEqual(observed[0]['leaseUntil'],before)
            self.ledger.revoke(self.record['grantId'])
            with self.assertRaises(ValueError):watcher._observe_starting_writer()
        self.backend.on_start=during_start
        with self.assertRaises(ValueError):self.live()
        self.assertEqual(observed[0]['state'],'STARTING')
        self.assertFalse(self.backend.resources)

    def test_slow_running_observer_leaves_watchdog_free(self):
        active=self.live()
        ready,release=threading.Event(),threading.Event()
        original=self.backend.healthy
        def health(generation,selected):
            if threading.current_thread().name=='observer-fixture':
                ready.set()
                if not release.wait(5):raise ControllerError('Observer fixture timeout')
            return original(generation,selected)
        self.backend.healthy=health
        outcomes=[]
        def observe():
            try:outcomes.append(self.new_controller().live(selection(self.actual),self.record['grantId'],
                expected_generation=active['generation'],observer=True))
            except BaseException as error:outcomes.append(error)
        thread=threading.Thread(target=observe,name='observer-fixture');thread.start()
        try:
            self.assertTrue(ready.wait(2))
            self.assertEqual(self.new_controller().watchdog_once()['state'],'RUNNING')
        finally:release.set();thread.join(3)
        self.assertFalse(thread.is_alive())
        if isinstance(outcomes[0],BaseException):raise outcomes[0]
        self.assertEqual(outcomes[0]['generation'],active['generation'])

    def test_failed_old_observer_cannot_stop_new_generation(self):
        active=self.live()
        observer=self.new_controller()
        original=self.backend.healthy
        fresh=grant(self.actual)
        def replace(generation,selected):
            self.backend.healthy=original
            self.new_controller().stop()
            self.issue(fresh)
            self.new_controller().live(selection(self.actual),fresh['grantId'])
            return True
        self.backend.healthy=replace
        with self.assertRaises(ValueError):observer.live(selection(self.actual),self.record['grantId'],
            expected_generation=active['generation'],observer=True)
        current=self.ledger.session('synthetic-space')[1]
        self.assertEqual(current['state'],'RUNNING')
        self.assertEqual(current['grantId'],fresh['grantId'])
        self.assertNotEqual(current['generation'],active['generation'])

    def test_revocation_and_expiry_watchdog(self):
        self.live()
        self.ledger.revoke(self.record['grantId'])
        self.assertEqual(self.controller.watchdog_once()['state'], 'STOPPED')
        self.assertFalse(self.backend.resources)
        fresh = grant(self.actual)
        self.issue(fresh)
        restarted = self.new_controller()
        restarted.live(selection(self.actual), fresh['grantId'])
        self.now += timedelta(hours=2)
        self.assertEqual(restarted.watchdog_once()['state'], 'STOPPED')

    def test_source_and_dependency_mutation(self):
        self.live()
        self.actual['closure']['application']['application/synthetic'] = 'f' * 64
        self.assertEqual(self.controller.watchdog_once()['state'], 'STOPPED')
        self.assertFalse(self.backend.resources)

    def test_mutation_during_start_is_terminated(self):
        self.backend.on_start = lambda: self.actual['identity'].update(expo='changed')
        with self.assertRaises(ValueError): self.live()
        self.assertFalse(self.backend.resources)
        self.assertEqual(self.ledger.session('synthetic-space')[1]['state'], 'STOPPED')

    def test_restart_cleans_old_generation_without_adoption(self):
        self.live()
        restarted = self.new_controller()
        self.assertEqual(restarted.recover()['state'], 'STOPPED')
        self.assertFalse(self.backend.resources)
        with self.assertRaises(LedgerError):
            restarted.live(selection(self.actual), self.record['grantId'])

    def test_failed_termination_blocks_replacement(self):
        self.live()
        self.backend.stop_failure = True
        with self.assertRaises(ControllerError): self.controller.stop()
        self.assertEqual(self.ledger.session('synthetic-space')[1]['state'], 'FAILED')
        self.backend.stop_failure = False
        self.assertEqual(self.new_controller().recover()['state'], 'STOPPED')

    def test_ledger_revoke_failure_still_stops_worker(self):
        self.live()
        original = self.ledger.revoke
        self.ledger.revoke = lambda _id: (_ for _ in ()).throw(OSError('synthetic disk failure'))
        try:
            with self.assertRaises(OSError): self.controller.stop()
        finally:
            self.ledger.revoke = original
        self.assertFalse(self.backend.resources)
        self.assertEqual(self.ledger.session('synthetic-space')[1]['state'], 'FAILED')

    def test_running_reuse_revocation_terminates(self):
        self.live()
        self.ledger.revoke(self.record['grantId'])
        with self.assertRaises(ValueError): self.live()
        self.assertFalse(self.backend.resources)

    def test_health_callback_revocation_prevents_running(self):
        original = self.backend.healthy
        def revoke_on_health(generation, selected):
            self.ledger.revoke(self.record['grantId'])
            return original(generation, selected)
        self.backend.healthy = revoke_on_health
        with self.assertRaises(ValueError): self.live()
        self.assertFalse(self.backend.resources)

    def test_queued_other_process_live_loses_to_stop_epoch(self):
        fresh = grant(self.actual)
        self.issue(fresh)
        queued = self.new_controller()
        entered, release = threading.Event(), threading.Event()
        original = queued._exclusive
        @contextmanager
        def delayed():
            entered.set()
            self.assertTrue(release.wait(3))
            with original(): yield
        queued._exclusive = delayed
        outcomes = []
        thread = threading.Thread(target=lambda: outcomes.append(self._queued_result(queued, fresh)))
        thread.start()
        self.assertTrue(entered.wait(3))
        self.controller.stop()
        release.set()
        thread.join(5)
        self.assertEqual(outcomes, ['ControllerError'])
        self.assertFalse(self.backend.resources)

    def test_queued_supervision_readback_loses_to_stop_epoch(self):
        queued = self.new_controller()
        entered, release = threading.Event(), threading.Event()
        def blocked_readback():
            entered.set()
            self.assertTrue(release.wait(3))
        queued.supervisor.require_ready = blocked_readback
        outcomes = []
        thread = threading.Thread(target=lambda: outcomes.append(self._queued_result(queued, self.record)))
        thread.start()
        self.assertTrue(entered.wait(3))
        self.controller.stop()
        release.set()
        thread.join(5)
        self.assertEqual(outcomes, ['ControllerError'])
        self.assertFalse(self.backend.resources)

    def _queued_result(self, controller, record):
        try:
            controller.live(selection(self.actual), record['grantId'])
        except Exception as error:
            return type(error).__name__
        return 'unexpected-success'

    def test_emergency_watchdog_fences_busy_controller(self):
        self.live()
        alternate = self.new_controller()
        @contextmanager
        def busy():
            raise ControllerError('Controller operation lock unavailable')
            yield
        alternate._exclusive = busy
        self.assertEqual(alternate.watchdog_once()['state'], 'FAILED')
        self.assertFalse(self.backend.resources)
        self.assertEqual(self.ledger.session('synthetic-space')[1]['state'], 'FAILED')

    def test_emergency_stop_fences_prestart_live_without_worker(self):
        queued = self.new_controller()
        entered, release = threading.Event(), threading.Event()
        def paused_probe():
            entered.set()
            self.assertTrue(release.wait(3))
            return copy.deepcopy(self.actual)
        queued.probe = paused_probe
        outcomes = []
        thread = threading.Thread(target=lambda: outcomes.append(self._queued_result(queued, self.record)))
        thread.start()
        self.assertTrue(entered.wait(3))
        stopper = self.new_controller()
        @contextmanager
        def busy():
            raise ControllerError('Controller operation lock unavailable')
            yield
        stopper._exclusive = busy
        self.assertEqual(stopper.stop()['state'], 'STOPPED')
        release.set()
        thread.join(5)
        self.assertEqual(outcomes, ['LedgerError'])
        self.assertFalse(self.backend.resources)

    def test_cross_generation_replay_and_concurrent_live(self):
        barrier = threading.Barrier(2)
        outcomes = []
        def attempt():
            barrier.wait()
            try: outcomes.append(self.live()['generation'])
            except Exception as error: outcomes.append(type(error).__name__)
        threads = [threading.Thread(target=attempt) for _ in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(5)
        self.assertEqual(len(outcomes), 2)
        self.assertEqual(len(set(outcomes)), 1)
        with self.assertRaises(ControllerError):
            self.controller.live(selection(self.actual), self.record['grantId'],
                                 expected_generation=uuid.uuid4().hex)

    def test_ledger_corruption_and_protected_state(self):
        with self.assertRaises(LedgerError):
            self.ledger.issue(grant(self.actual), {'decisionId': uuid.uuid4().hex}, None)
        self.ledger.path.write_bytes(b'corrupt')
        with self.assertRaises(Exception): self.ledger.read(self.record['grantId'])

    def test_clock_rollback_terminates_active_generation(self):
        self.live()
        self.now -= timedelta(minutes=1)
        self.assertEqual(self.controller.watchdog_once()['state'], 'STOPPED')
        self.assertFalse(self.backend.resources)

    def test_supervision_absence_denies_start(self):
        self.controller.supervisor = None
        with self.assertRaisesRegex(ControllerError, 'supervision unavailable'):
            self.live()
        self.assertFalse(self.backend.resources)

    def test_worker_identity_replacement_triggers_watchdog_stop(self):
        self.live()
        self.backend.identity = lambda _generation, _selected: 'replacement-process'
        self.assertEqual(self.controller.watchdog_once()['state'], 'STOPPED')
        self.assertFalse(self.backend.resources)

    def test_worker_cannot_mutate_ledger_without_mount(self):
        # Synthetic worker principal cannot traverse 0700 controller directory.
        self.assertEqual(self.ledger.directory.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.ledger.path.stat().st_mode & 0o777, 0o600)


class OwnerAuthorizationTests(unittest.TestCase):
    def test_exact_authenticated_run_and_independent_review(self):
        record = grant(inputs())
        record['reviewer'] = 'github-user-id:8'
        record['reviewEvidence'] = 'github-review-id:99'
        digest = reviewed_inputs_digest(record['inputs'])
        grant_digest = reviewed_grant_digest(record)
        decision = dict(decisionId=uuid.uuid4().hex, runId=10, runAttempt=1,
                        grantId=record['grantId'], approvedInputsSha256=digest,
                        approvedGrantSha256=grant_digest,
                        reviewId=99, approvedOperation='codespaces_live')
        run = dict(repositoryId=1496080772, workflowId=5, headSha='a'*40,
                   event='workflow_dispatch', actorId=7, runId=10, attempt=1,
                   status='in_progress', approvedInputsSha256=digest,
                   approvedGrantSha256=grant_digest,
                   grantId=record['grantId'], approvedOperation='codespaces_live')
        review = dict(id=99, repositoryId=1496080772, pr=3, head='a'*40,
                      inputsSha256=digest, reviewerId=8, blockingFindings=0,
                      status='approved')
        adapter = OwnerAuthorizationAdapter(owner_id=7, trusted_workflow_id=5,
                                            control_sha='a'*40,
                                            authenticated_run=lambda *_: run,
                                            authenticated_review=lambda *_: review)
        self.assertTrue(adapter(record, decision))
        review['reviewerId'] = 7
        self.assertFalse(adapter(record, decision))
        review['reviewerId'] = 8
        run['actorId'] = 9
        self.assertFalse(adapter(record, decision))
        run['actorId'] = 7
        decision['approvedInputsSha256'] = 'f'*64
        self.assertFalse(adapter(record, decision))


class SourceProbeTests(unittest.TestCase):
    def test_clean_tree_and_unexpected_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'source'
            deps = root / 'deps'
            archive = root / 'source.tar'
            source.mkdir()
            deps.mkdir()
            archive.write_bytes(b'synthetic-archive')
            (source / 'apps/mobile').mkdir(parents=True)
            (source / 'package.json').write_text('{}')
            (source / 'pnpm-lock.yaml').write_text('lockfileVersion: 9')
            (source / 'apps/mobile/index.js').write_text('export default 1')
            (deps / 'package.js').write_text('module.exports = 1')
            for command in (('init', '-q'), ('add', '.'),
                            ('-c', 'user.name=test', '-c', 'user.email=test@example.invalid',
                             'commit', '-qm', 'fixture')):
                subprocess.run(['git', '-C', str(source), *command], check=True,
                               capture_output=True)
            head = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
            probe = TrustedSourceProbe(source, deps, archive, pr=3, head=head, base='b'*40,
                archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(), codespace_id=123, workspace='synthetic-space',
                platform='android', toolchain={'node': 'fixture'}, identity={'expo': 'fixture'},
                worker_profile={'profile': 'fixture'}, policy_version='fixture')
            actual = probe()
            self.assertIn('apps/mobile/index.js', actual['closure']['application'])
            (source / 'apps/mobile/extra.js').write_text('unexpected')
            with self.assertRaises(SourceError): probe()
            (source / 'apps/mobile/extra.js').unlink()
            (deps / 'package.js').write_text('mutated')
            self.assertNotEqual(actual['closure']['transitiveDependencies'],
                                probe()['closure']['transitiveDependencies'])

    def test_index_assume_unchanged_does_not_hide_source_mutation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, deps, archive = root/'source', root/'deps', root/'archive.tar'
            (source/'apps/mobile').mkdir(parents=True)
            deps.mkdir()
            archive.write_bytes(b'archive')
            (source/'package.json').write_text('{}')
            (source/'pnpm-lock.yaml').write_text('lock')
            target = source/'apps/mobile/index.js'
            target.write_text('original')
            (deps/'package.js').write_text('dependency')
            for args in (('init', '-q'), ('add', '.'),
                         ('-c','user.name=test','-c','user.email=test@example.invalid',
                          'commit','-qm','fixture')):
                subprocess.run(['git','-C',str(source),*args], check=True, capture_output=True)
            head = subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'], text=True).strip()
            probe = TrustedSourceProbe(source, deps, archive, pr=3, head=head, base='b'*40,
                archive_sha256=hashlib.sha256(b'archive').hexdigest(), codespace_id=123,
                workspace='synthetic-space', platform='android', toolchain={'node':'fixture'},
                identity={'expo':'fixture'}, worker_profile={'profile':'fixture'}, policy_version='fixture')
            probe()
            for index_flag in ('--assume-unchanged', '--skip-worktree'):
                subprocess.run(['git','-C',str(source),'update-index',index_flag,
                                'apps/mobile/index.js'], check=True, capture_output=True)
                target.write_text('changed-' + index_flag)
                with self.assertRaises(SourceError): probe()
                target.write_text('original')
                subprocess.run(['git','-C',str(source),'update-index','--no-assume-unchanged',
                                'apps/mobile/index.js'], check=True, capture_output=True)
                subprocess.run(['git','-C',str(source),'update-index','--no-skip-worktree',
                                'apps/mobile/index.js'], check=True, capture_output=True)


class ExpoAdapterTests(unittest.TestCase):
    def test_default_managed_tunnel_command(self):
        self.assertEqual(expo_command(), ['pnpm', '--dir', '/workspace/apps/mobile',
            'exec', 'expo', 'start', '--go', '--tunnel', '--port', '8084'])
        self.assertNotIn('ngrok', expo_command())

    def test_invalid_worker_profile_rejected_before_docker(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ('source', 'deps', 'home'):
                (root / name).mkdir()
            with self.assertRaises(WorkerError):
                ExpoDockerWorker(source=root/'source', dependency_mounts={
                    '/workspace/node_modules': root/'deps'}, preview_home=root/'home',
                    image='node:latest', network='preview-net', health_probe=lambda *_: True)

    def test_docker_daemon_error_is_not_verified_absence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ('source', 'deps', 'home'):
                (root / name).mkdir()
            calls = []
            def daemon_down(command, **_options):
                calls.append(command)
                return subprocess.CompletedProcess(command, 1, '', 'permission denied')
            worker = ExpoDockerWorker(source=root/'source', dependency_mounts={
                '/workspace/node_modules': root/'deps'}, preview_home=root/'home',
                image='node@sha256:'+'a'*64, network='preview-net',
                health_probe=lambda *_: True, runner=daemon_down)
            with self.assertRaises(WorkerError):
                worker.stop('a'*32, {'head': 'b'*40})
            self.assertEqual(len(calls), 1)

    def test_worker_mount_assembly_must_match_source_probe(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            for name in ('source', 'deps', 'home', 'other-source'):
                (root / name).mkdir()
            worker = ExpoDockerWorker(source=root/'source', dependency_mounts={
                '/workspace/node_modules': root/'deps'}, preview_home=root/'home',
                image='node@sha256:'+'a'*64, network='preview-net',
                health_probe=lambda *_: True)
            probe = type('ProbeFixture', (), {'source': root/'source',
                                              'dependencies': root/'deps'})()
            profile = {'image': worker.image, 'network': worker.network,
                       'source': str(root/'source'), 'dependencies': str(root/'deps'),
                       'previewHome': str(root/'home'),
                       'mounts': {'/workspace/node_modules': str(root/'deps')}}
            self.assertTrue(worker.matches_probe(probe, {'workerProfile': profile}))
            probe.source = root/'other-source'
            self.assertFalse(worker.matches_probe(probe, {'workerProfile': profile}))


if __name__ == '__main__': unittest.main()
