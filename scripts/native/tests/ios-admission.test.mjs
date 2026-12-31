import assert from 'node:assert/strict';
import test from 'node:test';
import { admitIos } from '../ios-source.mjs';

const main = 'a'.repeat(40),
  head = 'b'.repeat(40);
const env = {
  GITHUB_REPOSITORY: 'im-tnyx/Tnyx',
  GITHUB_REPOSITORY_ID: '1496080772',
  GITHUB_REPOSITORY_OWNER_ID: '271889561',
  GITHUB_REF: 'refs/heads/main',
  GITHUB_EVENT_NAME: 'workflow_dispatch',
  GITHUB_ACTOR: 'im-tnyx',
  GITHUB_ACTOR_ID: '271889561',
  GITHUB_TRIGGERING_ACTOR: 'im-tnyx',
  GITHUB_RUN_ATTEMPT: '1',
  GITHUB_RUN_ID: '123',
  GITHUB_SHA: main,
  GITHUB_WORKFLOW_SHA: main,
  GITHUB_WORKFLOW_REF:
    'im-tnyx/Tnyx/.github/workflows/mobile-qa-build.yml@refs/heads/main',
  QA_PLATFORM: 'ios',
  QA_IOS_TARGET: 'simulator',
  QA_MODE: 'build',
  QA_SOURCE: 'pr',
  QA_SIGNING: 'ephemeral',
  QA_PR_NUMBER: '3',
  QA_EXPECTED_SHA: head,
};
const pr = {
  number: 3,
  state: 'open',
  draft: true,
  user: { login: 'im-tnyx', id: 271889561 },
  head: { repo: { id: 1496080772 }, ref: 'feature', sha: head },
  base: { repo: { id: 1496080772 }, ref: 'main', sha: main },
};
function api(path) {
  if (path === 'git/ref/heads/main')
    return { ref: 'refs/heads/main', object: { type: 'commit', sha: main } };
  if (path === 'pulls/3') return pr;
  if (path.startsWith('compare/'))
    return {
      base_commit: { sha: main },
      merge_base_commit: { sha: main },
      status: 'ahead',
      behind_by: 0,
      ahead_by: 1,
    };
  throw Error('Unexpected API');
}
test('Draft and Ready exact-SHA simulator admission', () => {
  assert.equal(admitIos(env, api).head, head);
  assert.equal(
    admitIos(env, (p) => (p === 'pulls/3' ? { ...pr, draft: false } : api(p)))
      .target,
    'simulator',
  );
});
test('main-only device signing input is distinct from simulator', () => {
  assert.throws(() => admitIos({ ...env, QA_IOS_TARGET: 'device' }, api));
  const device = {
    ...env,
    QA_IOS_TARGET: 'device',
    QA_SOURCE: 'main',
    QA_SIGNING: 'persistent-test',
    QA_PR_NUMBER: '',
    QA_EXPECTED_SHA: '',
  };
  assert.equal(admitIos(device, api).head, main);
  assert.throws(() => admitIos({ ...device, QA_IOS_TARGET: 'simulator' }, api));
});
test('iOS invalid actor/revision/run/source combinations fail closed', () => {
  for (const [key, value] of [
    ['QA_PLATFORM', 'all'],
    ['QA_IOS_TARGET', 'store'],
    ['GITHUB_RUN_ATTEMPT', '2'],
    ['GITHUB_ACTOR_ID', '1'],
    ['QA_EXPECTED_SHA', main],
    ['QA_SIGNING', 'production'],
    ['QA_PR_NUMBER', '3;id'],
    ['GITHUB_WORKFLOW_SHA', head],
    ['GITHUB_TRIGGERING_ACTOR', 'other'],
  ]) {
    assert.throws(() => admitIos({ ...env, [key]: value }, api));
  }
});
test('iOS source races and behind-main source are rejected', () => {
  let reads = 0;
  assert.throws(() =>
    admitIos(env, (p) =>
      p === 'pulls/3' && ++reads > 1 ? { ...pr, state: 'closed' } : api(p),
    ),
  );
  assert.throws(() =>
    admitIos(env, (p) =>
      p.startsWith('compare/') ? { ...api(p), behind_by: 1 } : api(p),
    ),
  );
});
test('explicit Apple activation requires the main device contract', () => {
  assert.throws(() => admitIos({ ...env, QA_IOS_SIGN: 'true' }, api));
  const device = {
    ...env,
    QA_IOS_TARGET: 'device',
    QA_SOURCE: 'main',
    QA_SIGNING: 'persistent-test',
    QA_PR_NUMBER: '',
    QA_EXPECTED_SHA: '',
    QA_IOS_SIGN: 'true',
  };
  assert.equal(admitIos(device, api).source, 'main');
  assert.throws(() => admitIos({ ...device, QA_SOURCE: 'pr' }, api));
  assert.throws(() => admitIos({ ...device, QA_IOS_TARGET: 'simulator' }, api));
});
