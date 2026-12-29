"""Offline trusted Codespace Stop readbacks; no GitHub API mutation."""

from contextlib import contextmanager
import threading
import unittest

from remote_stop import RemoteStopAdapter, RemoteStopError


class Controller:
    def __init__(self):
        self.workspace = 'synthetic-space'
        self.stop_requested = threading.Event()
        self.state = {'state': 'RUNNING', 'generation': 'a'*32}
        self.stops = 0

    @contextmanager
    def _exclusive(self):
        yield

    def _state(self):
        return 0, self.state

    def _terminate(self, _revision, state, *, revoke):
        self.stops += 1
        self.state = {'state': 'STOPPED', 'generation': None,
                      'stoppedGeneration': state.get('stoppedGeneration') or state['generation']}
        return self.state


class RemoteStopTests(unittest.TestCase):
    def setUp(self):
        self.controller = Controller()
        self.remote = {'id': 123, 'name': 'tnyx-preview', 'repositoryId': 1496080772,
                       'ownerId': 7, 'state': 'Available'}
        self.calls = []
        def stop(target_id):
            self.calls.append(target_id)
            self.remote['state'] = 'Shutdown'
            return {'id': target_id}
        self.adapter = RemoteStopAdapter(codespace_id=123, codespace_name='tnyx-preview',
            owner_id=7, controller=self.controller,
            authenticated_origin=lambda: {'repositoryId': 1496080772,
                                          'operation': 'codespaces_stop',
                                          'authenticated': True},
            read_target=lambda _id: dict(self.remote), stop_target=stop)

    def test_exact_local_then_remote_stop_and_idempotent_readback(self):
        result = self.adapter.stop(expected_generation='a'*32)
        self.assertEqual(result['codespace'], 'Shutdown')
        self.assertEqual(self.controller.stops, 1)
        self.assertEqual(self.calls, [123])
        result = self.adapter.stop(expected_generation='a'*32)
        self.assertFalse(result['remoteMutation'])
        self.remote['state'] = 'Available'
        with self.assertRaises(RemoteStopError):
            self.adapter.stop(expected_generation='b'*32)
        self.assertEqual(self.calls, [123])

    def test_stale_generation_and_wrong_target_fail_without_mutation(self):
        with self.assertRaises(RemoteStopError):
            self.adapter.stop(expected_generation='b'*32)
        self.assertFalse(self.calls)
        self.remote['repositoryId'] = 9
        with self.assertRaises(RemoteStopError):
            self.adapter.stop(expected_generation='a'*32)
        self.assertEqual(self.controller.stops, 1)
        self.assertFalse(self.calls)

    def test_remote_read_outage_still_terminates_local_worker(self):
        self.adapter.read_target = lambda _id: (_ for _ in ()).throw(OSError('offline'))
        with self.assertRaisesRegex(RemoteStopError, 'state unavailable'):
            self.adapter.stop(expected_generation='a'*32)
        self.assertEqual(self.controller.stops, 1)
        self.assertFalse(self.calls)

    def test_untrusted_origin_and_ambiguous_result(self):
        self.adapter.authenticated_origin = lambda: {'repositoryId': 1496080772,
            'operation': 'codespaces_stop', 'authenticated': False}
        with self.assertRaises(RemoteStopError):
            self.adapter.stop(expected_generation='a'*32)
        self.assertEqual(self.controller.stops, 0)
        self.adapter.authenticated_origin = lambda: {'repositoryId': 1496080772,
            'operation': 'codespaces_stop', 'authenticated': True}
        self.adapter.stop_target = lambda _id: {'id': 999}
        with self.assertRaises(RemoteStopError):
            self.adapter.stop(expected_generation='a'*32)
        self.assertEqual(self.controller.stops, 1)


if __name__ == '__main__': unittest.main()
