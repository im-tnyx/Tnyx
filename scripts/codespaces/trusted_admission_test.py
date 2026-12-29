"""Synthetic, credential-free checks of the offline Live admission core."""
import copy
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import threading
import unittest
import uuid

from trusted_admission import TrustedSession, validate_grant


NOW = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)


def inputs(head='a'):
    digest = 'd' * 64
    return dict(repository='im-tnyx/Tnyx', repositoryId=1496080772, pr=3,
                head=head * 40, base='b' * 40, tree='c' * 40,
                archiveSha256=digest, lockSha256='e' * 64,
                closure={key: ({key + '/synthetic': digest} if key in
                         ('application', 'manifests', 'lockfiles', 'transitiveDependencies') else {})
                         for key in ('application', 'expoConfig', 'metroConfig', 'babelConfig',
                                     'manifests', 'lockfiles', 'lifecycleScripts', 'expoPlugins',
                                     'nativeConfig', 'transitiveDependencies', 'otherRuntimeInputs')},
                toolchain={'node': 'synthetic-digest'}, identity={'expo': 'synthetic-digest'},
                workerProfile={'profile': 'synthetic-digest'}, codespaceId=123,
                workspace='synthetic-space', platform='android', policyVersion='offline-v1')


def selection(actual):
    return {k: copy.deepcopy(actual[k]) for k in
            ('repositoryId', 'pr', 'head', 'base', 'archiveSha256', 'lockSha256')}


def grant(actual):
    return dict(version=1, grantId=uuid.uuid4().hex, operation='codespaces_live',
                issuer='authenticated-owner', reviewer='independent-reviewer',
                reviewEvidence='synthetic-review-id',
                reviewConclusion=dict(humanReviewed=True, blockingFindings=0,
                                      residualCredentialExposureAccepted=True),
                issuedAt='2026-12-26T11:00:00Z', expiresAt='2026-12-26T13:00:00Z',
                sessionExpiresAt='2026-12-26T14:00:00Z', revocationEpoch=0,
                status='ACTIVE', inputs=copy.deepcopy(actual))


class Ledger:
    """Controller-only in-memory fixture; no production identity authentication."""
    def __init__(self):
        self.records = {}
        self.bound = {}
        self.epoch = 0

    def install(self, record):
        self.records[record['grantId']] = copy.deepcopy(record)

    def read(self, grant_id):
        record = self.records.get(grant_id)
        return copy.deepcopy(record) if record is not None else None

    def reserve(self, grant_id, generation):
        if grant_id in self.bound:
            raise ValueError('One start per grant')
        self.bound[grant_id] = generation

    def bound_generation(self, grant_id):
        return self.bound.get(grant_id)


class Backend:
    def __init__(self):
        self.active = None
        self.stop_failure = False
        self.on_start = None
        self.starts = 0

    def start(self, generation, selected):
        self.starts += 1
        self.active = {'generation': generation}
        if self.on_start:
            self.on_start()
        return self.active

    def healthy(self, runtime, generation, selected):
        return runtime is self.active and runtime['generation'] == generation

    def stop(self):
        if self.stop_failure:
            raise RuntimeError('Synthetic termination unverified')
        self.active = None


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.actual = inputs()
        self.record = grant(self.actual)
        self.ledger = Ledger()
        self.ledger.install(self.record)
        self.backend = Backend()
        self.now = NOW
        self.session = TrustedSession('synthetic-space', Path(self.temp.name) / 'state.json',
                                      self.backend, self.ledger, lambda: self.actual,
                                      lambda: self.now)

    def live(self, record=None, selected=None, **kwargs):
        record = record or self.record
        return self.session.live(selected or selection(self.actual),
                                 grant_id=record['grantId'], **kwargs)

    def test_valid_grant_and_exact_reuse(self):
        first = self.live()
        self.assertEqual(first['state'], 'RUNNING')
        self.assertEqual(self.live()['generation'], first['generation'])
        self.assertEqual(self.backend.starts, 1)

    def test_missing_owner_grant(self):
        self.ledger.records.clear()
        with self.assertRaisesRegex(ValueError, 'Missing Owner grant'): self.live()

    def test_malformed_grant(self):
        self.ledger.records[self.record['grantId']].pop('reviewer')
        with self.assertRaisesRegex(ValueError, 'Malformed grant'): self.live()

    def test_unauthorized_issuer(self):
        self.ledger.records[self.record['grantId']]['issuer'] = 'PR-author'
        with self.assertRaisesRegex(ValueError, 'Unauthorized grant issuer'): self.live()

    def test_wrong_repository_and_pr(self):
        for key, value in [('repositoryId', 1), ('pr', 4)]:
            with self.subTest(key=key):
                self.actual[key] = value
                with self.assertRaises(ValueError): self.live()
                self.actual[key] = self.record['inputs'][key]

    def test_wrong_source_sha(self):
        self.actual['head'] = 'f' * 40
        with self.assertRaises(ValueError): self.live()

    def test_expired_grant(self):
        self.now = datetime(2026, 12, 26, 13, tzinfo=timezone.utc)
        with self.assertRaisesRegex(ValueError, 'expired'): self.live()

    def test_revoked_grant_and_epoch(self):
        self.ledger.records[self.record['grantId']]['status'] = 'REVOKED'
        with self.assertRaisesRegex(ValueError, 'revoked'): self.live()
        self.ledger.records[self.record['grantId']]['status'] = 'ACTIVE'
        self.ledger.epoch += 1
        with self.assertRaisesRegex(ValueError, 'revoked'): self.live()

    def test_changed_executable_and_dependency_inputs(self):
        for category in ('application', 'transitiveDependencies', 'lockfiles'):
            with self.subTest(category=category):
                self.actual['closure'][category][next(iter(self.actual['closure'][category]))] = 'f' * 64
                with self.assertRaises(ValueError): self.live()
                self.actual = copy.deepcopy(self.record['inputs'])

    def test_stale_generation_and_cross_generation_replay(self):
        first = self.live()
        with self.assertRaisesRegex(ValueError, 'Stale generation'):
            self.live(expected='f' * 32, observer=True)
        self.session.stop()
        with self.assertRaisesRegex(ValueError, 'One start per grant'): self.live()
        self.assertNotEqual(self.session.state['generation'], first['generation'])

    def test_untrusted_runtime_cannot_mutate_copied_grant(self):
        copy_of_grant = self.ledger.read(self.record['grantId'])
        copy_of_grant['inputs']['head'] = 'f' * 40
        self.assertEqual(self.ledger.read(self.record['grantId'])['inputs']['head'], 'a' * 40)
        self.assertEqual(self.live()['state'], 'RUNNING')

    def test_source_change_during_startup(self):
        self.backend.on_start = lambda: self.actual.update(tree='f' * 40)
        with self.assertRaises(ValueError): self.live()
        self.assertIsNone(self.backend.active)
        self.assertEqual(self.session.state['state'], 'FAILED')

    def test_revocation_during_startup(self):
        self.backend.on_start = lambda: setattr(self.ledger, 'epoch', 1)
        with self.assertRaises(ValueError): self.live()
        self.assertIsNone(self.backend.active)

    def test_stop_without_grant_and_repeated_stop(self):
        self.ledger.records.clear()
        self.session.stop()
        self.session.stop()
        self.assertEqual(self.session.state['state'], 'STOPPED')

    def test_failed_termination_blocks_new_admission(self):
        self.live()
        self.backend.stop_failure = True
        with self.assertRaises(RuntimeError): self.session.stop()
        self.assertEqual(self.session.state['state'], 'FAILED')
        with self.assertRaisesRegex(ValueError, 'unverified'): self.live()

    def test_concurrent_live_requests_only_one_start(self):
        results = []
        threads = [threading.Thread(target=lambda: results.append(self.live()['generation'])) for _ in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0], results[1])
        self.assertEqual(self.backend.starts, 1)

    def test_no_automatic_refresh_without_new_grant(self):
        first = self.live()
        self.actual = inputs('f')
        with self.assertRaises(ValueError):
            self.live(selected=selection(self.actual), expected=first['generation'], observer=True)
        self.assertEqual(self.session.state['state'], 'STOPPED')
        self.assertIsNone(self.backend.active)
        with self.assertRaises(ValueError):
            self.live(selected=selection(self.actual), expected=first['generation'], observer=True)

    def test_reviewer_and_closure_required(self):
        self.ledger.records[self.record['grantId']]['reviewConclusion']['humanReviewed'] = False
        with self.assertRaises(ValueError): self.live()
        self.ledger.records[self.record['grantId']] = copy.deepcopy(self.record)
        self.actual['closure'].pop('metroConfig')
        with self.assertRaises(ValueError): self.live()

    def test_old_generation_binding_invalidates_running_session(self):
        first = self.live()
        self.ledger.bound[self.record['grantId']] = 'f' * 32
        with self.assertRaisesRegex(ValueError, 'another generation'):
            self.live(expected=first['generation'], observer=True)
        self.assertIsNone(self.backend.active)

    def test_observer_cannot_switch_pr_with_valid_new_grant(self):
        first = self.live()
        other = inputs()
        other['pr'] = 4
        self.actual = other
        second_grant = grant(other)
        self.ledger.install(second_grant)
        with self.assertRaisesRegex(ValueError, 'Observer cannot change selection'):
            self.live(second_grant, selection(other), expected=first['generation'], observer=True)
        self.assertEqual(self.backend.starts, 1)

    def test_wrong_workspace_and_aliased_ledger_record(self):
        self.actual['workspace'] = 'other-space'
        with self.assertRaisesRegex(ValueError, 'Wrong workspace'): self.live()
        self.actual['workspace'] = 'synthetic-space'
        alias = 'f' * 32
        self.ledger.records[alias] = copy.deepcopy(self.record)
        with self.assertRaisesRegex(ValueError, 'Grant lookup identity mismatch'):
            self.session.live(selection(self.actual), grant_id=alias)

    def test_revocation_in_reserve_or_health_never_leaves_running(self):
        original_reserve = self.ledger.reserve
        def revoke_on_reserve(grant_id, generation):
            original_reserve(grant_id, generation)
            self.ledger.epoch += 1
        self.ledger.reserve = revoke_on_reserve
        with self.assertRaisesRegex(ValueError, 'revoked'): self.live()
        self.assertEqual(self.backend.starts, 0)
        self.ledger.epoch = 0
        self.ledger.bound.clear()
        self.ledger.reserve = original_reserve
        original_healthy = self.backend.healthy
        def revoke_on_health(runtime, generation, selected):
            self.ledger.epoch += 1
            return original_healthy(runtime, generation, selected)
        self.backend.healthy = revoke_on_health
        with self.assertRaisesRegex(ValueError, 'revoked'): self.live()
        self.assertIsNone(self.backend.active)

    def test_running_expiry_or_revocation_stops_on_observation(self):
        first = self.live()
        self.now = datetime(2026, 12, 26, 13, tzinfo=timezone.utc)
        with self.assertRaisesRegex(ValueError, 'expired'):
            self.live(expected=first['generation'], observer=True)
        self.assertEqual(self.session.state['state'], 'STOPPED')
        self.assertIsNone(self.backend.active)

    def test_stop_serializes_following_live_grant(self):
        self.live()
        replacement = grant(self.actual)
        self.ledger.install(replacement)
        entered = threading.Event()
        release = threading.Event()
        original_stop = self.backend.stop
        def paused_stop():
            entered.set()
            self.assertTrue(release.wait(3))
            original_stop()
        self.backend.stop = paused_stop
        stopper = threading.Thread(target=self.session.stop)
        stopper.start()
        self.assertTrue(entered.wait(3))
        errors = []
        def attempted_live():
            try: self.live(replacement)
            except ValueError as error: errors.append(str(error))
        starter = threading.Thread(target=attempted_live)
        starter.start()
        release.set()
        stopper.join(3)
        starter.join(3)
        self.assertFalse(stopper.is_alive() or starter.is_alive())
        self.assertEqual(errors, ['Stop is pending or unverified'])
        self.assertEqual(self.live(replacement)['state'], 'RUNNING')
        self.assertEqual(self.session.grant_id, replacement['grantId'])
        self.assertEqual(self.live(replacement)['state'], 'RUNNING')

    def test_stop_cancels_queued_live_but_new_explicit_live_works(self):
        original_enter = self.session.enter
        queued = threading.Event()
        stopping = threading.Event()
        errors = []
        def signalled_enter():
            if threading.current_thread().name == 'queued-live': queued.set()
            if threading.current_thread().name == 'stopper': stopping.set()
            return original_enter()
        self.session.enter = signalled_enter
        self.session.lock.acquire()
        def queued_live():
            try: self.live()
            except ValueError as error: errors.append(str(error))
        live_thread = threading.Thread(target=queued_live, name='queued-live')
        stop_thread = threading.Thread(target=self.session.stop, name='stopper')
        try:
            live_thread.start()
            self.assertTrue(queued.wait(3))
            stop_thread.start()
            self.assertTrue(stopping.wait(3))
        finally:
            self.session.lock.release()
        live_thread.join(3)
        stop_thread.join(3)
        self.assertFalse(live_thread.is_alive() or stop_thread.is_alive())
        self.assertEqual(errors, ['Stop invalidated queued Live'])
        self.assertEqual(self.backend.starts, 0)
        self.assertEqual(self.session.state['state'], 'STOPPED')
        self.assertEqual(self.live()['state'], 'RUNNING')

    def test_stop_lock_timeout_cancels_active_startup_and_blocks_reuse(self):
        entered = threading.Event()
        release = threading.Event()
        errors = []
        def paused_start():
            entered.set()
            self.assertTrue(release.wait(3))
        self.backend.on_start = paused_start
        def starter():
            try: self.live()
            except ValueError as error: errors.append(str(error))
        thread = threading.Thread(target=starter)
        thread.start()
        self.assertTrue(entered.wait(3))
        original_enter = self.session.enter
        def timed_out_enter():
            if threading.current_thread() is threading.main_thread():
                raise ValueError('Session controller busy')
            return original_enter()
        self.session.enter = timed_out_enter
        try:
            with self.assertRaisesRegex(ValueError, 'busy'): self.session.stop()
        finally:
            self.session.enter = original_enter
            release.set()
        thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertIn('Stop cancelled active Live', errors)
        self.assertEqual(self.session.state['state'], 'FAILED')
        self.assertIsNone(self.backend.active)
        with self.assertRaisesRegex(ValueError, 'unverified'): self.live()


if __name__ == '__main__': unittest.main()
