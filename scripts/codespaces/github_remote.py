"""Bounded GitHub Codespaces Stop transport for the trusted external runner.

No request is made during construction. Never run this inside the target
Codespace: stopping it would kill the process before the Shutdown readback.
"""

import http.client
import json
import os
import re
import time

from remote_stop import RemoteStopAdapter
from trusted_admission import REPOSITORY, REPOSITORY_ID


TARGET = (55382543, 'orange-guide-69j74gg74vjpf5r9v', 271889561)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('Duplicate response field')
    return result


class GitHubRemoteError(ValueError):
    pass


class GitHubHTTPS:
    """Fixed-host REST client. Token values never appear in errors or results."""

    def __init__(self, token):
        if not isinstance(token, str) or not token or '\n' in token or '\r' in token:
            raise GitHubRemoteError('Codespaces credential unavailable')
        self._token = token

    def __call__(self, method, path, timeout):
        base = '/user/codespaces/' + TARGET[1]
        if (method, path) not in (('GET', base), ('POST', base + '/stop')):
            raise GitHubRemoteError('Unsupported Codespaces request')
        connection = http.client.HTTPSConnection('api.github.com', timeout=timeout)
        try:
            connection.request(method, path, headers={
                'Accept': 'application/vnd.github+json',
                'Authorization': 'Bearer ' + self._token,
                'X-GitHub-Api-Version': '2026-03-10',
                'User-Agent': 'tnyx-trusted-codespace-stop',
            })
            response = connection.getresponse()
            data = response.read(1_048_577)
            if len(data) > 1_048_576:
                raise GitHubRemoteError('Codespaces response too large')
            try:
                body = json.loads(data, object_pairs_hook=_unique) if data else None
            except (UnicodeDecodeError, ValueError):
                raise GitHubRemoteError('Codespaces response invalid') from None
            return response.status, body
        except (OSError, TimeoutError):
            raise GitHubRemoteError('Codespaces API unavailable') from None
        finally:
            connection.close()


class GitHubCodespaceStop:
    """Exact identity, bounded polling and no-wake Stop-only API callbacks."""

    def __init__(self, *, codespace_id, name, owner_id, request, editing_codespace=None,
                 attempts=12, interval_seconds=2, timeout_seconds=10,
                 sleeper=time.sleep):
        if ((codespace_id, name, owner_id) != TARGET or type(codespace_id) is not int
                or type(owner_id) is not int or owner_id <= 0
                or not isinstance(name, str)
                or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9-]{2,80}', name)
                or not callable(request) or not callable(sleeper)
                or type(attempts) is not int or not 1 <= attempts <= 30
                or not 0 < interval_seconds <= 10
                or not 0 < timeout_seconds <= 15):
            raise GitHubRemoteError('Exact bounded Codespace Stop configuration required')
        if (os.environ.get('CODESPACE_NAME', '').lower() == name
                or os.environ.get('CODESPACES') == 'true'
                or not isinstance(editing_codespace, str)
                or not editing_codespace or editing_codespace.lower() == name):
            raise GitHubRemoteError('Cannot exclude the editing Codespace')
        self.codespace_id, self.name, self.owner_id = codespace_id, name, owner_id
        self.request, self.attempts = request, attempts
        self.interval_seconds, self.timeout_seconds, self.sleeper = (
            interval_seconds, timeout_seconds, sleeper)
        self.path = '/user/codespaces/' + name

    def _call(self, method, path):
        try:
            status, body = self.request(method, path, self.timeout_seconds)
        except Exception:
            raise GitHubRemoteError('Codespaces API outcome unavailable') from None
        if type(status) is not int or status != 200 or type(body) is not dict:
            raise GitHubRemoteError('Codespaces API response unverified')
        return body

    def _identity(self, body):
        if (type(body.get('id')) is not int or body.get('id') != self.codespace_id or body.get('name') != self.name
                or type(body.get('repository')) is not dict
                or type(body['repository'].get('id')) is not int
                or body['repository'].get('id') != REPOSITORY_ID
                or body['repository'].get('full_name') != REPOSITORY
                or type(body.get('owner')) is not dict
                or type(body['owner'].get('id')) is not int
                or body['owner'].get('id') != self.owner_id
                or body.get('state') not in ('Available', 'Shutdown', 'ShuttingDown')):
            raise GitHubRemoteError('Dedicated Codespace identity or state changed')
        return body

    def read_target(self, codespace_id):
        if type(codespace_id) is not int or codespace_id != self.codespace_id:
            raise GitHubRemoteError('Wrong dedicated Codespace')
        body = self._identity(self._call('GET', self.path))
        return {'id': body['id'], 'name': body['name'],
                'repositoryId': body['repository']['id'],
                'ownerId': body['owner']['id'], 'state': body['state']}

    def _stop_target(self, codespace_id):
        if type(codespace_id) is not int or codespace_id != self.codespace_id:
            raise GitHubRemoteError('Wrong dedicated Codespace')
        before = self._identity(self._call('GET', self.path))
        if before['state'] == 'Shutdown':
            return {'id': self.codespace_id, 'mutated': False}
        if before['state'] == 'Available':
            self._identity(self._call('POST', self.path + '/stop'))
        for index in range(self.attempts):
            after = self._identity(self._call('GET', self.path))
            if after['state'] == 'Shutdown':
                return {'id': self.codespace_id, 'mutated': before['state'] == 'Available'}
            if index + 1 < self.attempts:
                self.sleeper(self.interval_seconds)
        raise GitHubRemoteError('Dedicated Codespace Shutdown not verified')

    def stop(self, *, expected_generation, authenticated_origin, authenticated_teardown,
             workflow_id, control_sha):
        """Only the trusted runner may supply origin and protected Stop readbacks."""
        if (type(workflow_id) is not int or workflow_id <= 0
                or not re.fullmatch(r'[a-f0-9]{40}', control_sha)
                or not callable(authenticated_teardown)):
            raise GitHubRemoteError('Controller or trusted control identity invalid')

        def authenticate():
            # Read through the protected runner, never take dispatch JSON as evidence.
            origin = authenticated_origin()
            expected = dict(repositoryId=REPOSITORY_ID, operation='codespaces_stop',
                            authenticated=True, actorId=self.owner_id,
                            event='workflow_dispatch', ref='refs/heads/main',
                            workflowId=workflow_id, headSha=control_sha,
                            codespaceId=self.codespace_id, workspace=self.name,
                            generation=expected_generation, status='in_progress')
            if (type(origin) is not dict or origin != expected or
                    any(type(origin[k]) is not type(v) for k, v in expected.items())):
                raise GitHubRemoteError('Untrusted Stop origin')
            return origin

        return RemoteStopAdapter(
            codespace_id=self.codespace_id, codespace_name=self.name, owner_id=self.owner_id,
            controller=None, authenticated_origin=authenticate,
            read_target=self.read_target, stop_target=self._stop_target
        ).stop(expected_generation=expected_generation,
               authenticated_teardown=authenticated_teardown)
