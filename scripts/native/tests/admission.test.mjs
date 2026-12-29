import assert from 'node:assert/strict';
import test from 'node:test';
import { selectQaSource } from '../select-qa-source.mjs';

const main = 'a'.repeat(40);
const head = 'b'.repeat(40);
const env = {
  GITHUB_REPOSITORY: 'im-tnyx/Tnyx', GITHUB_REPOSITORY_ID: '1496080772',
  GITHUB_REPOSITORY_OWNER_ID: '271889561', GITHUB_REF: 'refs/heads/main',
  GITHUB_EVENT_NAME: 'workflow_dispatch', GITHUB_ACTOR: 'im-tnyx',
  GITHUB_ACTOR_ID: '271889561', GITHUB_TRIGGERING_ACTOR: 'im-tnyx',
  GITHUB_RUN_ATTEMPT: '1', GITHUB_RUN_ID: '123', GITHUB_SHA: main,
  GITHUB_WORKFLOW_SHA: main,
  GITHUB_WORKFLOW_REF: 'im-tnyx/Tnyx/.github/workflows/mobile-qa-build.yml@refs/heads/main',
  QA_SOURCE: 'pr', QA_SIGNING: 'ephemeral', QA_PR_NUMBER: '3', QA_EXPECTED_SHA: head,
  QA_PLATFORM: 'android', QA_MODE: 'build',
};
const pr = {
  number: 3, state: 'open', draft: true, user: { login: 'im-tnyx', id: 271889561 },
  head: { repo: { id: 1496080772 }, ref: 'feature', sha: head },
  base: { repo: { id: 1496080772 }, ref: 'main', sha: main },
};
function api(changed = pr) {
  return (path) => {
    if (path === 'git/ref/heads/main') return { ref: 'refs/heads/main', object: { type: 'commit', sha: main } };
    if (path === 'pulls/3') return changed;
    if (path.startsWith('compare/')) return { base_commit: { sha: main }, merge_base_commit: { sha: main }, status: 'ahead', behind_by: 0, ahead_by: 1 };
    throw Error('Unexpected mocked API endpoint');
  };
}
test('native PR admission requires exact expected SHA and valid workflow identity', () => {
  assert.equal(selectQaSource(env, api()).head, head);
  for (const key of ['QA_EXPECTED_SHA', 'GITHUB_WORKFLOW_REF', 'GITHUB_WORKFLOW_SHA', 'GITHUB_RUN_ID']) {
    for (const value of ['', 'wrong', main]) {
      if (value === env[key]) continue;
      assert.throws(() => selectQaSource({ ...env, [key]: value }, api()));
    }
  }
});
test('native admission rejects unsupported mode, signing, actor and invalid PR number', () => {
  for (const [key, value] of [['QA_PLATFORM', 'ios'], ['QA_MODE', 'publish'], ['QA_SIGNING', 'production'],
    ['QA_SIGNING', 'persistent-test'], ['GITHUB_ACTOR', 'other'], ['GITHUB_TRIGGERING_ACTOR', 'other'],
    ['GITHUB_RUN_ATTEMPT', '2'], ['QA_PR_NUMBER', '3;id'], ['QA_PR_NUMBER', '0']]) {
    assert.throws(() => selectQaSource({ ...env, [key]: value }, api()));
  }
});
test('native admission rejects closed, foreign, stale and changing PRs', () => {
  for (const changed of [{ ...pr, state: 'closed' }, { ...pr, head: { ...pr.head, repo: { id: 1 } } },
    { ...pr, base: { ...pr.base, sha: 'c'.repeat(40) } },
    { ...pr, head: { ...pr.head, sha: 'c'.repeat(40) } }]) {
    assert.throws(() => selectQaSource(env, api(changed)));
  }
  let reads = 0;
  const stable = api();
  assert.throws(() => selectQaSource(env, (path) => {
    if (path === 'pulls/3' && ++reads > 1) return { ...pr, state: 'closed' };
    return stable(path);
  }));
});
