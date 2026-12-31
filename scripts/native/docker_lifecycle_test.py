"""Fault injection; these tests are not live daemon evidence."""
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import docker_lifecycle as module
from docker_lifecycle import Lifecycle, LifecycleError, LifecycleInterrupted


class FakeDocker:
    def __init__(self):
        self.items = {}
        self.calls = []
        self.remove_faults = []
        self.create_fault = None
        self.unavailable = False
        self.retain = False
        self.state = {'Running': False, 'ExitCode': 0, 'OOMKilled': False}
        self.start_timeout = False

    def __call__(self, args, **options):
        self.calls.append(args)
        if self.unavailable:
            raise OSError('synthetic daemon unavailable')
        args = args[1:]
        output = b''
        if args[0] == 'create' or (len(args) > 1 and args[1] == 'create'):
            kind = 'container' if args[0] == 'create' else args[0]
            name = args[args.index('--name') + 1] if kind == 'container' else args[-1]
            labels = dict(args[i+1].split('=', 1) for i, word in enumerate(args) if word == '--label')
            self.items[(kind, name)] = {'id': str(len(self.items) + 1).zfill(64), 'labels': labels}
            if self.create_fault:
                raise self.create_fault
        elif args[0] == 'start':
            if self.start_timeout:
                raise subprocess.TimeoutExpired(['docker', 'start'], options['timeout'])
            output = b'synthetic-output'
        elif args[1] == 'ls':
            name = args[args.index('--filter') + 1].split('=', 1)[1]
            output = '\n'.join(n for k, n in self.items if k == args[0] and name in n).encode()
        elif args[1] == 'inspect':
            item = self.items[(args[0], args[-1])]
            fmt = args[args.index('--format') + 1]
            output = (json.dumps(self.state).encode() if 'State' in fmt else
                      item['id'].encode() if '.Id' in fmt else json.dumps(item['labels']).encode())
        elif args[1] == 'rm':
            if self.remove_faults:
                fault = self.remove_faults.pop(0)
                if isinstance(fault, BaseException):
                    raise fault
                if fault:
                    return subprocess.CompletedProcess(args, fault, b'', b'synthetic-error')
            key = next((key for key, value in self.items.items()
                        if key[0] == args[0] and (key[1] == args[-1] or value['id'] == args[-1])), None)
            if not self.retain and key:
                del self.items[key]
        else:
            raise AssertionError(args)
        return subprocess.CompletedProcess(args, 0, output, b'')


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)
        self.fake = FakeDocker()
        self.life = Lifecycle('a' * 32, self.path / 'journal.json', runner=self.fake,
                              cleanup_seconds=2, command_seconds=.1)

    def create(self, role='builder', kind='container'):
        return self.life.create(kind, role, *(['image', 'sleep', '30'] if kind == 'container' else []))

    def test_existing_execution_journal_is_not_overwritten(self):
        self.life.checkpoint()
        before = self.life.journal.read_bytes()
        with self.assertRaisesRegex(ValueError, 'existing execution journal'):
            Lifecycle('a' * 32, self.life.journal)
        self.assertEqual(self.life.journal.read_bytes(), before)

    def test_resource_identity_change_preserves_replacement(self):
        name = self.create()
        self.fake.items[('container', name)]['id'] = 'f' * 64
        report = self.life.cleanup()
        self.assertFalse(report['verified'])
        self.assertIn(('container', name), self.fake.items)

    def test_registration_precedes_create_attempt(self):
        original = self.fake.__call__
        def check(args, **kwargs):
            if args[1] == 'create':
                data = json.loads(self.life.journal.read_text())
                self.assertTrue(data['resources'][0]['eligible'])
            return original(args, **kwargs)
        self.life.runner = check
        self.create()
        self.assertTrue(self.life.cleanup()['verified'])

    def test_create_succeeds_but_client_times_out(self):
        self.fake.create_fault = subprocess.TimeoutExpired('docker', .1)
        with self.assertRaises(subprocess.TimeoutExpired):
            self.create()
        self.assertTrue(self.life.cleanup()['verified'])
        self.assertFalse(self.fake.items)

    def test_partial_create_nonzero_client(self):
        original = self.fake.__call__
        def failed(args, **kwargs):
            result = original(args, **kwargs)
            if args[1] == 'create':
                result.returncode = 1
            return result
        self.life.runner = failed
        with self.assertRaises(LifecycleError):
            self.create()
        self.assertTrue(self.life.cleanup()['verified'])

    def timeout_role(self, role):
        self.fake.start_timeout = True
        receipt = {}
        with self.assertRaises(subprocess.TimeoutExpired):
            with self.life.session(receipt, self.path / 'receipt.json'):
                self.life.run(role, 'image', 'sleep', '30', timeout=.1)
        self.assertEqual(receipt['primaryFailureStage'], role)
        self.assertEqual(receipt['primaryOutcome'], 'failed')
        self.assertTrue(receipt['lifecycle']['verified'])
        self.assertFalse(self.fake.items)

    def test_capture_timeout(self):
        self.timeout_role('capture')

    def test_signer_timeout(self):
        self.timeout_role('signer')

    def test_verifier_timeout(self):
        self.timeout_role('verifier')

    def test_first_timeout_does_not_skip_later_resources(self):
        self.create('first')
        self.create('later')
        self.fake.remove_faults = [subprocess.TimeoutExpired('docker', .1)]
        report = self.life.cleanup()
        self.assertTrue(report['verified'])
        self.assertEqual(len(report['resources'][1]['attempts']), 2)
        self.assertFalse(self.fake.items)

    def test_first_oserror_does_not_skip_later_resources(self):
        self.create('first')
        self.create('later')
        self.fake.remove_faults = [OSError('synthetic')]
        self.assertTrue(self.life.cleanup()['verified'])
        self.assertFalse(self.fake.items)

    def test_nonzero_cleanup_retries_successfully(self):
        self.create()
        self.fake.remove_faults = [1, 1, 0]
        self.assertTrue(self.life.cleanup()['verified'])
        self.assertEqual(len(self.life.resources[0]['attempts']), 3)

    def test_exhaustion_is_bounded_and_later_resources_attempted(self):
        self.create('first')
        self.create('later')
        self.fake.remove_faults = [1, 1, 1]
        report = self.life.cleanup()
        self.assertFalse(report['verified'])
        self.assertEqual(len(report['unresolved']), 1)
        self.assertEqual(self.life.resources[0]['absence'], 'verified-absent')

    def test_removal_acknowledgement_is_not_absence(self):
        self.create()
        self.fake.retain = True
        self.assertFalse(self.life.cleanup()['verified'])

    def test_daemon_unavailable_is_unknown_not_absent(self):
        self.create()
        self.fake.unavailable = True
        report = self.life.cleanup()
        self.assertFalse(report['verified'])
        self.assertEqual(report['resources'][0]['absence'], 'unverified')

    def test_ownership_mismatch_blocks_removal(self):
        name = self.create()
        self.fake.items[('container', name)]['labels'] = {}
        self.assertFalse(self.life.cleanup()['verified'])
        self.assertFalse(any(c[2] == 'rm' for c in self.fake.calls if len(c) > 2))

    def test_same_label_preexisting_collision_is_preserved(self):
        name = 'tnyx-lc-' + 'a' * 32 + '-builder'
        self.fake.items[('container', name)] = {'id': 'b'*64, 'labels': {
            'dev.tnyx.controller': 'native-lifecycle-v1', 'dev.tnyx.execution': 'a'*32,
            'dev.tnyx.role': 'builder'}}
        with self.assertRaisesRegex(LifecycleError, 'collision'):
            self.create()
        self.life.cleanup()
        self.assertIn(('container', name), self.fake.items)

    def test_original_failure_survives_cleanup_failure(self):
        receipt = {}
        primary = ValueError('original synthetic failure')
        with self.assertRaises(ValueError) as raised:
            with self.life.session(receipt, self.path / 'receipt.json'):
                self.create()
                self.fake.unavailable = True
                raise primary
        self.assertIs(raised.exception, primary)
        self.assertEqual(receipt['primaryErrorType'], 'ValueError')
        self.assertFalse(receipt['lifecycle']['verified'])

    def test_verified_artifact_cannot_override_incomplete_cleanup(self):
        receipt = {'inspection': {'verified': True}}
        with self.assertRaises(LifecycleError):
            with self.life.session(receipt, self.path / 'receipt.json'):
                self.create()
                self.fake.retain = True
        self.assertEqual(receipt['primaryOutcome'], 'completed')
        self.assertEqual(receipt['status'], 'failed')
        self.assertEqual(receipt['finalAcceptance'], 'rejected')

    def test_unrelated_resources_preserved(self):
        sentinel = ('volume', 'unrelated-sentinel')
        self.fake.items[sentinel] = {'id': 'f'*64, 'labels': {}}
        self.create()
        self.assertTrue(self.life.cleanup()['verified'])
        self.assertEqual(list(self.fake.items), [sentinel])

    def test_successful_execution_remains_valid(self):
        receipt = {}
        with self.life.session(receipt, self.path / 'receipt.json'):
            result = self.life.run('verifier', 'image', 'true')
            self.assertEqual(result.stdout, b'synthetic-output')
        self.assertEqual(json.loads((self.path / 'receipt.json').read_text())['status'], 'verified')
        self.assertFalse(self.fake.items)

    def test_dependency_cleanup_order(self):
        self.create('net', 'network')
        self.create('output', 'volume')
        self.create('keeper')
        self.create('builder')
        self.assertTrue(self.life.cleanup()['verified'])
        kinds = [c[1] for c in self.fake.calls if c[2] == 'rm']
        self.assertEqual(kinds, ['container', 'container', 'volume', 'network'])

    def test_creation_never_seen_remains_unresolved(self):
        original = self.fake.__call__
        def unavailable_create(args, **kwargs):
            if args[1] == 'create':
                raise subprocess.TimeoutExpired('docker', .1)
            return original(args, **kwargs)
        self.life.runner = unavailable_create
        with self.assertRaises(subprocess.TimeoutExpired):
            self.create()
        self.assertFalse(self.life.cleanup()['verified'])

    def test_repeated_interruption_defers_until_cleanup_finished(self):
        receipt = {}
        original = self.fake.__call__
        def interrupt(args, **kwargs):
            if args[2] == 'rm':
                signal.raise_signal(signal.SIGTERM)
                signal.raise_signal(signal.SIGINT)
            return original(args, **kwargs)
        with self.assertRaises(LifecycleInterrupted):
            with self.life.session(receipt, self.path / 'receipt.json'):
                self.create()
                self.life.runner = interrupt
                signal.raise_signal(signal.SIGINT)
        self.assertTrue(receipt['lifecycle']['verified'])
        self.assertEqual(len(self.life.interruptions), 3)

    def test_journal_failure_before_create_sends_no_request(self):
        with patch.object(self.life, 'checkpoint', side_effect=OSError('synthetic')):
            with self.assertRaises(OSError):
                self.create()
        self.assertFalse(self.fake.calls)

    def test_receipt_publication_failure_uses_separate_diagnostic(self):
        original = module.atomic_json
        def publish(path, value):
            if Path(path).name == 'receipt.json' and value.get('status') != 'in-progress':
                raise OSError('synthetic')
            return original(path, value)
        with patch.object(module, 'atomic_json', side_effect=publish), self.assertRaises(OSError):
            with self.life.session({}, self.path / 'receipt.json'):
                self.create()
        diagnostic = json.loads((self.path / 'receipt-failure.json').read_text())
        self.assertTrue(diagnostic['cleanupVerified'])
        self.assertEqual(json.loads((self.path / 'receipt.json').read_text())['status'], 'in-progress')

    def test_signal_during_receipt_publication_rejects_success(self):
        original = module.atomic_json
        sent = False
        def publish(path, value):
            nonlocal sent
            if Path(path).name == 'receipt.json' and value.get('status') == 'verified' and not sent:
                sent = True
                signal.raise_signal(signal.SIGTERM)
            return original(path, value)
        with patch.object(module, 'atomic_json', side_effect=publish), self.assertRaises(LifecycleError):
            with self.life.session({}, self.path / 'receipt.json'):
                self.create()
        self.assertEqual(json.loads((self.path / 'receipt.json').read_text())['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
