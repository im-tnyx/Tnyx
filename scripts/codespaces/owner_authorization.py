"""Fail-closed adapter for authenticated hosted Owner decisions.

No PR file, actor name, dispatch input or SHA by itself authorizes Live.
The trusted caller must supply authenticated GitHub API readbacks and an
independent, protected executable-review receipt. No network client lives here.
"""

import hashlib
import json

from trusted_admission import REPOSITORY_ID


def reviewed_inputs_digest(inputs):
    raw = json.dumps(inputs, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def reviewed_grant_digest(grant):
    raw = json.dumps(grant, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


class OwnerAuthorizationAdapter:
    def __init__(self, *, owner_id, trusted_workflow_id, control_sha,
                 authenticated_run, authenticated_review):
        if not callable(authenticated_run) or not callable(authenticated_review):
            raise ValueError('Authenticated hosted readbacks required')
        self.owner_id = owner_id
        self.trusted_workflow_id = trusted_workflow_id
        self.control_sha = control_sha
        self.authenticated_run = authenticated_run
        self.authenticated_review = authenticated_review

    def __call__(self, grant, decision):
        if type(grant) is not dict or type(decision) is not dict:
            return False
        if set(decision) != {'decisionId', 'runId', 'runAttempt', 'grantId',
                            'approvedInputsSha256', 'approvedGrantSha256',
                            'reviewId', 'approvedOperation'}:
            return False
        if (decision['grantId'] != grant.get('grantId')
                or decision['approvedOperation'] != 'codespaces_live'
                or decision['approvedInputsSha256'] != reviewed_inputs_digest(grant.get('inputs'))
                or decision['approvedGrantSha256'] != reviewed_grant_digest(grant)):
            return False
        try:
            run = self.authenticated_run(decision['runId'], decision['runAttempt'])
            review = self.authenticated_review(decision['reviewId'])
        except Exception:
            return False
        if type(run) is not dict or type(review) is not dict:
            return False
        return (run.get('repositoryId') == REPOSITORY_ID
                and run.get('workflowId') == self.trusted_workflow_id
                and run.get('headSha') == self.control_sha
                and run.get('event') == 'workflow_dispatch'
                and run.get('actorId') == self.owner_id
                and run.get('runId') == decision['runId']
                and run.get('attempt') == decision['runAttempt']
                and run.get('status') == 'in_progress'
                and run.get('approvedInputsSha256') == decision['approvedInputsSha256']
                and run.get('approvedGrantSha256') == decision['approvedGrantSha256']
                and run.get('grantId') == decision['grantId']
                and run.get('approvedOperation') == 'codespaces_live'
                and review.get('id') == decision['reviewId']
                and review.get('repositoryId') == REPOSITORY_ID
                and review.get('pr') == grant.get('inputs', {}).get('pr')
                and review.get('head') == grant.get('inputs', {}).get('head')
                and review.get('inputsSha256') == decision['approvedInputsSha256']
                and review.get('reviewerId') not in (None, self.owner_id)
                and grant.get('reviewer') == 'github-user-id:' + str(review.get('reviewerId'))
                and grant.get('reviewEvidence') == 'github-review-id:' + str(review.get('id'))
                and review.get('blockingFindings') == 0
                and review.get('status') == 'approved')
