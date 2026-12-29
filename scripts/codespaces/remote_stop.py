"""Trusted local teardown followed by external, exact-target shutdown."""

import re

from trusted_admission import REPOSITORY_ID


class RemoteStopError(ValueError):
    pass


class RemoteStopAdapter:
    def __init__(self, *, codespace_id, codespace_name, owner_id, controller,
                 authenticated_origin, read_target, stop_target):
        if (type(codespace_id) is not int or codespace_id <= 0
                or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9-]{2,80}', codespace_name)
                or type(owner_id) is not int or owner_id <= 0
                or not all(callable(x) for x in (authenticated_origin, read_target, stop_target))):
            raise RemoteStopError('Trusted dedicated Stop configuration required')
        self.codespace_id = codespace_id
        self.codespace_name = codespace_name
        self.owner_id = owner_id
        self.controller = controller
        self.authenticated_origin = authenticated_origin
        self.read_target = read_target
        self.stop_target = stop_target

    def _read(self):
        try:
            target = self.read_target(self.codespace_id)
        except Exception:
            raise RemoteStopError('Dedicated Codespace state unavailable') from None
        if (type(target) is not dict or target.get('id') != self.codespace_id
                or target.get('name') != self.codespace_name
                or target.get('repositoryId') != REPOSITORY_ID
                or target.get('ownerId') != self.owner_id
                or target.get('state') not in ('Available', 'ShuttingDown', 'Shutdown')):
            raise RemoteStopError('Dedicated Codespace identity/state ambiguous')
        return target

    def _authenticate(self, expected_generation):
        if not isinstance(expected_generation, str) or not re.fullmatch(r'[a-f0-9]{32}', expected_generation):
            raise RemoteStopError('Expected generation required')
        try:
            origin = self.authenticated_origin()
        except Exception:
            raise RemoteStopError('Trusted Stop origin unavailable') from None
        if (type(origin) is not dict or origin.get('repositoryId') != REPOSITORY_ID
                or origin.get('operation') != 'codespaces_stop'
                or origin.get('authenticated') is not True):
            raise RemoteStopError('Stop origin not authenticated')

    def stop(self, *, expected_generation, authenticated_teardown=None):
        """Stop local worker/tunnel, then remotely stop only the dedicated target."""
        self._authenticate(expected_generation)
        if authenticated_teardown is not None:
            # External runner survives Codespace shutdown. Only the installed,
            # disabled release can return this response over a trusted channel.
            try:
                receipt = authenticated_teardown(expected_generation)
            except Exception:
                raise RemoteStopError('Local Stop unavailable') from None
            if type(receipt) is not dict or receipt != {
                    'workspace': self.codespace_name, 'status': 'STOPPED',
                    'generation': expected_generation, 'activation': 'DISABLED'}:
                raise RemoteStopError('Protected generation teardown unverified')
            return self._shutdown()
        with self.controller._exclusive():
            self.terminate_locked(self.controller, expected_generation)
            return self._shutdown()

    @staticmethod
    def terminate_locked(controller, expected_generation):
        revision, state = controller._state()
        generation = (state.get('stoppedGeneration') if state['state'] == 'STOPPED'
                      else state['generation'])
        if generation != expected_generation:
            raise RemoteStopError('Stale Stop generation')
        controller.stop_requested.set()
        local = controller._terminate(revision, state, revoke=True)
        if local['state'] != 'STOPPED' or local.get('stoppedGeneration') != expected_generation:
            raise RemoteStopError('Local worker/tunnel termination unverified')

    def _shutdown(self):
        target = self._read()
        if target['state'] == 'Shutdown':
            return {'local': 'STOPPED', 'tunnel': 'TERMINATED_WITH_WORKER',
                    'codespace': 'Shutdown', 'remoteMutation': False}
        try:
            receipt = self.stop_target(self.codespace_id)
        except Exception:
            raise RemoteStopError('Remote Stop request outcome ambiguous') from None
        if (type(receipt) is not dict or receipt.get('id') != self.codespace_id
                or type(receipt.get('mutated', True)) is not bool):
            raise RemoteStopError('Remote Stop receipt ambiguous')
        after = self._read()
        if after['state'] != 'Shutdown':
            raise RemoteStopError('Dedicated Codespace shutdown unverified')
        return {'local': 'STOPPED', 'tunnel': 'TERMINATED_WITH_WORKER',
                'codespace': 'Shutdown', 'remoteMutation': receipt.get('mutated', True)}
