"""Offline GitHub Codespaces Stop response fixtures; no network or credentials."""

import copy
from unittest.mock import patch
import unittest

from remote_stop_test import Controller
from remote_stop import RemoteStopAdapter, RemoteStopError

from github_remote import GitHubCodespaceStop, GitHubRemoteError


NAME = 'orange-guide-69j74gg74vjpf5r9v'
SPACE = {'id': 55382543, 'name': NAME, 'state': 'Available',
         'repository': {'id': 1496080772, 'full_name': 'im-tnyx/Tnyx'},
         'owner': {'id': 271889561}}


class Responses:
    def __init__(self, states=('Available', 'ShuttingDown', 'Shutdown')):
        self.states = iter(states)
        self.calls = []

    def __call__(self, method, path, timeout):
        self.calls.append((method, path, timeout))
        body = copy.deepcopy(SPACE)
        if method == 'GET':
            body['state'] = next(self.states)
        else:
            body['state'] = 'ShuttingDown'
        return 200, body


def transport(responses, **kwargs):
    return GitHubCodespaceStop(codespace_id=SPACE['id'], name=NAME,
                               owner_id=SPACE['owner']['id'],
                               request=responses, editing_codespace='other-space',
                               sleeper=lambda _: None, **kwargs)


class GitHubRemoteTests(unittest.TestCase):
    def test_stop_polls_for_shutdown(self):
        responses = Responses(('Available', 'Available', 'ShuttingDown', 'Shutdown'))
        client = transport(responses)
        self.assertEqual(client.read_target(SPACE['id'])['state'], 'Available')
        self.assertEqual(client._stop_target(SPACE['id']), {'id': SPACE['id'], 'mutated': True})
        self.assertEqual([call[0] for call in responses.calls],
                         ['GET', 'GET', 'POST', 'GET', 'GET'])

    def test_shutdown_is_idempotent(self):
        responses = Responses(('Shutdown',))
        self.assertEqual(transport(responses)._stop_target(SPACE['id']),
                         {'id': SPACE['id'], 'mutated': False})
        self.assertEqual([call[0] for call in responses.calls], ['GET'])

    def test_identity_change_blocks_post(self):
        def wrong(method, path, timeout):
            body = copy.deepcopy(SPACE)
            body['repository']['id'] = 7
            return 200, body
        with self.assertRaises(GitHubRemoteError):
            transport(wrong)._stop_target(SPACE['id'])

    def test_editing_space_refused(self):
        with self.assertRaisesRegex(GitHubRemoteError, 'editing'):
            GitHubCodespaceStop(codespace_id=SPACE['id'], name=NAME,
                                owner_id=271889561, request=Responses(),
                                editing_codespace=NAME)

    def test_ambiguous_and_timeout_fail_closed(self):
        with self.assertRaises(GitHubRemoteError):
            transport(lambda *_: (202, None))._stop_target(SPACE['id'])
        responses = Responses(('Available', 'Available', 'ShuttingDown'))
        with self.assertRaisesRegex(GitHubRemoteError, 'not verified'):
            transport(responses, attempts=2)._stop_target(SPACE['id'])

    def test_integrated_generation_origin_and_shutdown(self):
        responses = Responses(('Available', 'Available', 'ShuttingDown', 'Shutdown',
                               'Shutdown', 'Shutdown'))
        controller = Controller()
        controller.workspace = NAME
        client = transport(responses)
        origin = dict(repositoryId=1496080772, operation='codespaces_stop',
                      authenticated=True, actorId=271889561, event='workflow_dispatch',
                      ref='refs/heads/main', workflowId=4, headSha='c'*40,
                      codespaceId=SPACE['id'], workspace=NAME, generation='a'*32,
                      status='in_progress')
        def teardown(generation):
            with controller._exclusive():
                RemoteStopAdapter.terminate_locked(controller, generation)
            return dict(workspace=NAME, status='STOPPED', generation=generation,
                        activation='DISABLED')

        def stop(callback=teardown):
            return client.stop(authenticated_teardown=callback, expected_generation='a'*32,
                               authenticated_origin=lambda: origin, workflow_id=4,
                               control_sha='c'*40)
        origin['actorId'] = 9
        with self.assertRaises(RemoteStopError):
            stop()
        self.assertEqual((controller.stops, responses.calls), (0, []))
        origin['actorId'] = 271889561
        with self.assertRaises(RemoteStopError):
            stop(lambda _: {'status': 'STOPPED'})
        self.assertEqual(responses.calls, [])
        self.assertEqual(stop()['tunnel'], 'TERMINATED_WITH_WORKER')
        self.assertFalse(stop()['remoteMutation'])
        self.assertEqual([m for m, _, _ in responses.calls].count('POST'), 1)

    def test_transitional_retry_never_reposts_or_accepts_wrong_types(self):
        responses = Responses(('ShuttingDown', 'Shutdown'))
        transport(responses)._stop_target(SPACE['id'])
        self.assertEqual([m for m, _, _ in responses.calls], ['GET', 'GET'])
        for field in ({'state': 'Stopping'}, {'id': float(SPACE['id'])},
                      {'owner': {'id': 2}}, {'name': 'other'}):
            with self.assertRaises(GitHubRemoteError):
                transport(lambda *_: (200, dict(SPACE, **field)))._stop_target(SPACE['id'])
        with patch.dict('os.environ', CODESPACE_NAME=NAME):
            with self.assertRaises(GitHubRemoteError):
                transport(responses)

    def test_wrong_target_refused_without_network(self):
        responses = Responses()
        with self.assertRaises(GitHubRemoteError):
            transport(responses)._stop_target(9)
        self.assertEqual(responses.calls, [])


if __name__ == '__main__':
    unittest.main()
