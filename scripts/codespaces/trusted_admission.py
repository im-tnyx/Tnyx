"""Offline Live admission core. Only a separate trusted controller may supply its inputs.

This module does not authenticate an Owner, fetch GitHub state, or launch Expo.
The caller must keep the ledger and source probe outside the PR worker boundary.
"""

import copy
import hashlib
import json
from datetime import datetime, timezone
import re
import threading
import uuid

from local_session import Session, require


REPOSITORY = 'im-tnyx/Tnyx'
REPOSITORY_ID = 1496080772
OPERATION = 'codespaces_live'
REQUIRED_CLOSURE = frozenset({
    'application', 'expoConfig', 'metroConfig', 'babelConfig', 'manifests',
    'lockfiles', 'lifecycleScripts', 'expoPlugins', 'nativeConfig',
    'transitiveDependencies', 'otherRuntimeInputs',
})
REQUIRED_INPUTS = frozenset({
    'repository', 'repositoryId', 'pr', 'head', 'base', 'tree', 'archiveSha256',
    'lockSha256', 'closure', 'toolchain', 'identity', 'workerProfile',
    'codespaceId', 'workspace', 'platform', 'policyVersion',
})
REQUIRED_GRANT = frozenset({
    'version', 'grantId', 'operation', 'issuer', 'reviewer', 'reviewEvidence',
    'reviewConclusion', 'issuedAt', 'expiresAt', 'sessionExpiresAt',
    'revocationEpoch', 'status', 'inputs',
})


def _sha(value, length):
    return isinstance(value, str) and re.fullmatch(r'[a-f0-9]{%d}' % length, value) is not None


def _instant(value):
    require(isinstance(value, str), 'Invalid timestamp')
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('Invalid timestamp') from None
    require(result.tzinfo is not None, 'Timestamp must have timezone')
    return result.astimezone(timezone.utc)


def validate_grant(grant, actual, generation, now, epoch):
    """Compare a trusted ledger record against a fresh trusted source probe.

    Hashes identify the reviewed inputs; they do not authenticate human review.
    """
    require(type(grant) is dict and set(grant) == REQUIRED_GRANT, 'Malformed grant')
    require(type(actual) is dict and set(actual) == REQUIRED_INPUTS, 'Incomplete source probe')
    require(type(grant['version']) is int and grant['version'] in (1, 2)
            and grant['operation'] == OPERATION, 'Wrong grant operation')
    require(_sha(grant['grantId'], 32), 'Invalid grant ID')
    require(grant['issuer'] == 'authenticated-owner', 'Unauthorized grant issuer')
    review = grant['reviewConclusion']
    if grant['version'] == 2:
        validate_solo_review(grant)
    else:
        require(type(review) is dict and set(review) == {'humanReviewed', 'blockingFindings', 'residualCredentialExposureAccepted'}
            and review['humanReviewed'] is True and review['blockingFindings'] == 0
            and review['residualCredentialExposureAccepted'] is True, 'Executable review incomplete')
        require(isinstance(grant['reviewer'], str) and grant['reviewer']
            and grant['reviewer'] != grant['issuer']
            and isinstance(grant['reviewEvidence'], str) and grant['reviewEvidence'], 'Independent review missing')
    require(grant['status'] == 'ACTIVE' and type(grant['revocationEpoch']) is int
            and grant['revocationEpoch'] == epoch, 'Grant revoked')
    issued, expiry, session_expiry = (_instant(grant[k]) for k in ('issuedAt', 'expiresAt', 'sessionExpiresAt'))
    require(issued <= now < expiry <= session_expiry, 'Grant expired or invalid')
    if grant['version'] == 2:
        require((session_expiry-issued).total_seconds() <= 1200, 'Solo Owner authorization exceeds twenty minutes')
    require(type(grant['inputs']) is dict and grant['inputs'] == actual, 'Reviewed executable inputs changed')
    require(actual['repository'] == REPOSITORY and actual['repositoryId'] == REPOSITORY_ID,
            'Wrong repository')
    require(type(actual['pr']) is int and actual['pr'] > 0, 'Wrong PR')
    require(all(_sha(actual[k], 40) for k in ('head', 'base', 'tree'))
            and all(_sha(actual[k], 64) for k in ('archiveSha256', 'lockSha256')),
            'Invalid source identity')
    closure = actual['closure']
    require(type(closure) is dict and set(closure) == REQUIRED_CLOSURE, 'Incomplete executable closure')
    for category, entries in closure.items():
        require(type(entries) is dict, 'Malformed executable closure')
        for path, digest in entries.items():
            require(isinstance(path, str) and path and not path.startswith(('/', '\\'))
                    and '..' not in path.split('/') and _sha(digest, 64),
                    'Invalid executable input digest')
    require(closure['application'] and closure['manifests'] and closure['lockfiles']
            and closure['transitiveDependencies'], 'Missing executable inputs')
    for field in ('toolchain', 'identity', 'workerProfile'):
        require(type(actual[field]) is dict and actual[field], 'Missing control/profile identity')
    require(isinstance(actual['codespaceId'], int) and actual['codespaceId'] > 0
            and isinstance(actual['workspace'], str) and actual['workspace']
            and actual['platform'] in ('android', 'ios', 'all')
            and isinstance(actual['policyVersion'], str) and actual['policyVersion'],
            'Invalid execution identity')
    require(_sha(generation, 32), 'Invalid generation')
    return copy.deepcopy(grant)


def validate_solo_review(grant):
    """Advisory reviews never authenticate a human or authorize execution."""
    review = grant['reviewConclusion']
    require(grant['inputs'].get('policyVersion') == 'solo-owner-v2'
            and grant['reviewer'] == 'advisory-only'
            and isinstance(grant['reviewEvidence'], str)
            and re.fullmatch(r'advisory-sha256:[a-f0-9]{64}', grant['reviewEvidence']) is not None,
            'Explicit Solo Owner policy required')
    require(type(review) is dict and set(review) == {
        'ownerReviewed', 'blockingFindings', 'residualCredentialExposureAccepted', 'advisoryReviews'}
        and review['ownerReviewed'] is True and type(review['blockingFindings']) is int
        and review['blockingFindings'] == 0 and review['residualCredentialExposureAccepted'] is True,
        'Explicit Owner executable-risk approval required')
    evidence = review['advisoryReviews']
    require(type(evidence) is list and len(evidence) == 3, 'Three scoped advisory reviews required')
    roles, sessions = set(), set()
    for item in evidence:
        require(type(item) is dict and set(item) == {'role', 'session', 'head', 'evidenceSha256', 'blockingFindings', 'relationship'}
                and item['role'] in ('Engineering', 'Security', 'DevOps')
                and isinstance(item['session'], str) and 0 < len(item['session']) <= 200
                and item['head'] == grant['inputs']['head'] and _sha(item['evidenceSha256'], 64)
                and item['relationship'] == 'non-implementing'
                and type(item['blockingFindings']) is int and item['blockingFindings'] == 0,
                'Advisory review scope invalid')
        roles.add(item['role']); sessions.add(item['session'])
    require(len(roles) == 3 and len(sessions) == 3, 'Distinct advisory review records required')
    raw=json.dumps(evidence,sort_keys=True,separators=(',', ':'),ensure_ascii=False).encode()
    require(grant['reviewEvidence'] == 'advisory-sha256:' + hashlib.sha256(raw).hexdigest(),
            'Advisory evidence digest changed')


class TrustedSession(Session):
    """Serial offline controller: ledger and probe are controller-owned callables.

    The ledger must atomically reserve(grantId, generation), read(grantId), and
    expose its revocation epoch. A live worker cannot reach these objects.
    """
    def __init__(self, workspace, state_path, backend, ledger, probe, clock):
        super().__init__(workspace, state_path, backend)
        self.ledger = ledger
        self.probe = probe
        self.clock = clock
        self.grant_id = None
        self.fence_lock = threading.Lock()
        self.stop_epoch = 0
        self.explicit_stop_epoch = 0
        self.pending_stops = 0
        self.stop_unverified = False

    def _check(self, grant_id, selected, generation):
        actual = copy.deepcopy(self.probe())
        require(type(actual) is dict and type(selected) is dict
                and all(k in actual and k in selected for k in
                        ('repositoryId', 'pr', 'head', 'base', 'archiveSha256', 'lockSha256')),
                'Incomplete selected source')
        require(all(actual[k] == selected[k] for k in
                    ('repositoryId', 'pr', 'head', 'base', 'archiveSha256', 'lockSha256')),
                'Selected source changed')
        require(actual['workspace'] == self.state['workspace'], 'Wrong workspace')
        grant = self.ledger.read(grant_id)
        require(grant is not None, 'Missing Owner grant')
        require(_sha(grant_id, 32) and type(grant) is dict
                and grant.get('grantId') == grant_id, 'Grant lookup identity mismatch')
        return validate_grant(grant, actual, generation, self.clock(), self.ledger.epoch)

    def _check_reserved(self, grant_id, generation):
        require(self.ledger.bound_generation(grant_id) == generation,
                'Grant bound to another generation')

    def _stop(self):
        with self.fence_lock:
            self.stop_epoch += 1
        return super()._stop()

    def _require_no_stop(self, arrival_explicit_epoch):
        with self.fence_lock:
            require(not self.stop_unverified and self.pending_stops == 0
                    and self.explicit_stop_epoch == arrival_explicit_epoch,
                    'Stop cancelled active Live')

    def live(self, selected, *, grant_id, expected=None, observer=False):
        """Explicit Live or running-only refresh. Never accepts caller eligibility."""
        selected = copy.deepcopy(selected)
        with self.fence_lock:
            require(not self.stop_unverified and self.pending_stops == 0,
                    'Stop is pending or unverified')
            arrival_epoch = self.stop_epoch
            arrival_explicit_epoch = self.explicit_stop_epoch
        self.enter()
        try:
            with self.fence_lock:
                require(self.pending_stops == 0 and arrival_epoch == self.stop_epoch,
                        'Stop invalidated queued Live')
            self._require_no_stop(arrival_explicit_epoch)
            require(expected is None or expected == self.state['generation'], 'Stale generation')
            require(not observer or (expected is not None and self.state['state'] == 'RUNNING'),
                    'Observer cannot wake session')
            require(not observer or (self.state['selected'] is not None
                    and selected.get('repositoryId') == self.state['selected']['repositoryId']
                    and selected.get('pr') == self.state['selected']['pr']),
                    'Observer cannot change selection')
            require(self.state['state'] != 'FAILED', 'Failed termination requires reconciliation')
            generation = self.state['generation'] if self.state['state'] == 'RUNNING' else uuid.uuid4().hex
            try:
                self._check(grant_id, selected, generation)
            except BaseException:
                if self.state['state'] in ('RUNNING', 'STARTING'):
                    self._stop()
                raise
            if self.state['state'] == 'RUNNING' and self.state['selected'] == selected and self.grant_id == grant_id:
                try:
                    self._check_reserved(grant_id, generation)
                    require(self.backend.healthy(self.state['runtime'], generation, selected),
                            'Runtime identity/health mismatch')
                    self._check(grant_id, selected, generation)
                    self._check_reserved(grant_id, generation)
                    self._require_no_stop(arrival_explicit_epoch)
                except BaseException:
                    self.failed()
                    raise
                return copy.deepcopy(self.state)
            if self.state['state'] == 'RUNNING':
                self._stop()
            generation = uuid.uuid4().hex
            self._check(grant_id, selected, generation)
            self.ledger.reserve(grant_id, generation)
            self._check_reserved(grant_id, generation)
            self._check(grant_id, selected, generation)
            self._require_no_stop(arrival_explicit_epoch)
            self.state.update(state='STARTING', generation=generation, selected=selected, runtime=None)
            self.grant_id = grant_id
            try:
                self.save()
                self._require_no_stop(arrival_explicit_epoch)
                runtime = self.backend.start(generation, selected)
                self.state['runtime'] = runtime
                self._check(grant_id, selected, generation)
                self._check_reserved(grant_id, generation)
                self._require_no_stop(arrival_explicit_epoch)
                require(self.backend.healthy(runtime, generation, selected), 'Startup health failed')
                self._check(grant_id, selected, generation)
                self._check_reserved(grant_id, generation)
                self._require_no_stop(arrival_explicit_epoch)
                self.state['state'] = 'RUNNING'
                self.save()
            except BaseException:
                self.failed()
                raise
            return copy.deepcopy(self.state)
        finally:
            self.lock.release()

    def stop(self):
        with self.fence_lock:
            self.stop_epoch += 1
            self.explicit_stop_epoch += 1
            self.pending_stops += 1
        completed = False
        try:
            self.enter()
            try:
                result = self._stop()
                self.grant_id = None
                completed = True
                return result
            finally:
                self.lock.release()
        finally:
            with self.fence_lock:
                self.pending_stops -= 1
                self.stop_unverified = not completed
