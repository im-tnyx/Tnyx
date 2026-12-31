import test from 'node:test';
import {
  mkdtempSync,
  mkdirSync,
  existsSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import {
  requireTestSigning,
  requireSigningMode,
} from '../../native/signing-policy.mjs';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import {
  projectEnvironment,
  requireOwnerDispatch,
  cleanEnvironment,
} from '../common.mjs';
import { validatePR } from '../../codespaces/pull-latest-pr.mjs';
import {
  validateCodespace,
  ensureDedicatedPreviewAvailable,
} from '../../codespaces/wake-preview.mjs';
import {
  patchHost,
  checkBundle,
  pinWrapper,
} from '../../native/prepare-android.mjs';
import {
  patchQaLocalNetworkRequest,
  QA_LOCAL_NETWORK_SOURCE,
} from '../../native/local-network.mjs';
import {
  formatMainCardSummary,
  recordPreparedCard,
  requirePreparedCard,
  publishMainCard,
  selectCardBranch,
  verifyCardLaunch,
  verifyMainSource,
  verifyOtaBundle,
} from '../main-card.mjs';
import {
  requireCardChannelIsolation,
  requireManualCardCompatibility,
} from '../publication-coordination.mjs';
import { stopDedicatedPreview } from '../../codespaces/stop-preview.mjs';
import {
  assertUnmapped,
  draftBranch,
  formatDraftSummary,
  requireDraftBundle,
  requireIsolation,
  selectDraftPreview,
  selectOtaPreview,
  requireReadyDestination,
  otaBranch,
  recordArtifactIntegrity,
  requireOtaBundle,
  verifySourceTree,
  formatOtaSummary,
  verifyPublishedOta,
  requirePublicationExit,
} from '../draft-preview.mjs';
import {
  requireRuntimeProject,
  requirePreviewConfig,
  requireHostedProjectMetadata,
  requireHostedProject,
} from '../expo-identity.mjs';
import { selectQaSource } from '../../native/select-qa-source.mjs';

const require = createRequire(import.meta.url);
test('persistent test signing rejects unset, disabled and malformed credentials', () => {
  assert.doesNotThrow(() => requireSigningMode('ephemeral'));
  assert.doesNotThrow(() => requireSigningMode('persistent-test'));
  for (const mode of ['', undefined, 'false', 'production', 'unexpected']) {
    assert.throws(() => requireSigningMode(mode));
  }
  const settings = {
    MOBILE_SIGNING_ENABLED: 'true',
    ANDROID_CERT_SHA256: 'a'.repeat(64),
    ANDROID_KEYSTORE_BASE64: 'synthetic',
    ANDROID_KEYSTORE_PASSWORD: 'synthetic',
    ANDROID_KEY_ALIAS: 'test-key',
    ANDROID_KEY_PASSWORD: 'synthetic',
  };
  assert.doesNotThrow(() => requireTestSigning(settings));
  for (const name of Object.keys(settings)) {
    for (const value of ['', 'false']) {
      assert.throws(() => requireTestSigning({ ...settings, [name]: value }));
    }
  }
  for (const fingerprint of ['AA:BB', 'A'.repeat(64), 'a'.repeat(63)]) {
    assert.throws(() =>
      requireTestSigning({ ...settings, ANDROID_CERT_SHA256: fingerprint }),
    );
  }
});
const config = require('../../../apps/mobile/app.config.js');
const project = {
  EXPO_OWNER: 'test-owner',
  EXPO_SLUG: 'test-app',
  EAS_PROJECT_ID: '11111111-2222-4333-8444-555555555555',
};
const dispatch = {
  GITHUB_REPOSITORY: 'im-tnyx/Tnyx',
  GITHUB_REPOSITORY_ID: '1496080772',
  GITHUB_REPOSITORY_OWNER_ID: '271889561',
  GITHUB_REF: 'refs/heads/main',
  GITHUB_EVENT_NAME: 'workflow_dispatch',
  GITHUB_ACTOR: 'im-tnyx',
  GITHUB_ACTOR_ID: '271889561',
  GITHUB_TRIGGERING_ACTOR: 'im-tnyx',
  GITHUB_RUN_ATTEMPT: '1',
  GITHUB_SHA: 'a'.repeat(40),
};

test('Expo identity uses supplied variables and preserves unrelated config', () => {
  const previous = { ...process.env };
  try {
    Object.assign(process.env, project);
    for (const [variant, id] of [
      ['preview', 'dev.tnyx.preview'],
      ['production', 'com.tnyx'],
    ]) {
      process.env.TNYX_APP_VARIANT = variant;
      const result = config({
        config: { plugins: ['expo-router'], extra: { preserved: true } },
      });
      assert.equal(result.owner, project.EXPO_OWNER);
      assert.equal(result.slug, project.EXPO_SLUG);
      assert.equal(result.extra.eas.projectId, project.EAS_PROJECT_ID);
      assert.equal(
        result.updates.url,
        `https://u.expo.dev/${project.EAS_PROJECT_ID}`,
      );
      assert.equal(result.android.package, id);
      assert.equal(result.ios.bundleIdentifier, id);
      assert.equal(result.extra.preserved, true);
      assert.deepEqual(result.plugins, ['expo-router']);
    }
    process.env.TNYX_APP_VARIANT = 'preview';
    delete process.env.EXPO_OWNER;
    assert.throws(() => config({ config: {} }), /repository variables/);
    process.env.TNYX_APP_VARIANT = 'qa';
    const qa = config({ config: { slug: 'local-qa' } });
    assert.equal(qa.updates.enabled, false);
    assert.equal(qa.owner, undefined);
    assert.equal(qa.extra.eas, undefined);
    process.env.TNYX_APP_VARIANT = 'invalid';
    assert.throws(() => config({ config: {} }), /Unknown/);
  } finally {
    for (const key of Object.keys(process.env))
      if (!(key in previous)) delete process.env[key];
    Object.assign(process.env, previous);
  }
});

test('public variables support environment and GitHub fallback without defaults', () => {
  assert.deepEqual(
    projectEnvironment(project, () => {
      throw Error('unnecessary read');
    }),
    project,
  );
  assert.deepEqual(
    projectEnvironment({}, (name) => project[name]),
    project,
  );
  assert.throws(() => projectEnvironment({}, () => 'false'), /Invalid/);
  assert.throws(
    () => projectEnvironment({ ...project, EXPO_SLUG: 'bad;command' }),
    /Invalid/,
  );
});

test('owner dispatch rejects forks, changed identities, PR events, reruns and branch refs', () => {
  assert.doesNotThrow(() => requireOwnerDispatch(dispatch));
  for (const key of Object.keys(dispatch)) {
    assert.throws(
      () => requireOwnerDispatch({ ...dispatch, [key]: 'wrong' }),
      /dispatch/,
    );
    const missing = { ...dispatch };
    delete missing[key];
    assert.throws(() => requireOwnerDispatch(missing), /dispatch/);
  }
});

test('build environment excludes credential and Actions output channels', () => {
  const previous = process.env.EXPO_TOKEN;
  process.env.EXPO_TOKEN = 'synthetic-secret';
  try {
    const env = cleanEnvironment({ TNYX_APP_VARIANT: 'qa' });
    for (const key of [
      'GH_TOKEN',
      'GITHUB_TOKEN',
      'EXPO_TOKEN',
      'ACTIONS_RUNTIME_TOKEN',
      'GITHUB_OUTPUT',
    ]) {
      assert.equal(env[key], undefined);
    }
  } finally {
    if (previous === undefined) delete process.env.EXPO_TOKEN;
    else process.env.EXPO_TOKEN = previous;
  }
});

test('PR sync rejects fork, non-owner, closed and stale target metadata', () => {
  const pr = {
    number: 3,
    state: 'open',
    user: { login: 'im-tnyx', id: 271889561 },
    head: { repo: { id: 1496080772 }, ref: 'feature', sha: 'b'.repeat(40) },
    base: { repo: { id: 1496080772 }, ref: 'main' },
  };
  assert.equal(validatePR(pr, '3'), pr.head.sha);
  for (const invalid of [
    { ...pr, state: 'closed' },
    { ...pr, user: { login: 'im-tnyx', id: 1 } },
    { ...pr, head: { ...pr.head, repo: { id: 1 } } },
    { ...pr, base: { ...pr.base, ref: 'feature' } },
    { ...pr, head: { ...pr.head, sha: 'bad' } },
  ])
    assert.throws(() => validatePR(invalid, 3));
  assert.throws(() => validatePR(pr, '3;id'));
});

test('Codespace selection requires immutable repository and owner IDs', () => {
  const space = {
    name: 'example-space',
    id: 123,
    repository: { id: 1496080772, full_name: 'im-tnyx/Tnyx' },
    owner: { login: 'im-tnyx', id: 271889561 },
  };
  assert.doesNotThrow(() => validateCodespace(space, 'example-space', '123'));
  for (const [name, id] of [
    ['false', 'false'],
    ['example-space', '456'],
    ['example-space;id', '123'],
  ]) {
    assert.throws(() => validateCodespace(space, name, id));
  }
  assert.throws(() =>
    validateCodespace(
      { ...space, repository: { id: 1 } },
      'example-space',
      '123',
    ),
  );
});

test('offline host patch and development prelude fail closed on template changes', () => {
  const host =
    'package dev.tnyx.preview\nExpoReactHostFactory.getDefaultReactHost(\napplicationContext)';
  const factory =
    'useDevSupport: Boolean jsBundleAssetPath: String = "index.android.bundle"';
  assert.match(patchHost(host, factory), /useDevSupport = false/);
  assert.throws(() => patchHost(host + host, factory));
  assert.throws(() => patchHost(host, 'changed factory'));
  assert.throws(() => patchQaLocalNetworkRequest('unreviewed source'));
  assert.match(QA_LOCAL_NETWORK_SOURCE, /shouldRequest.*false/);
  assert.doesNotThrow(() => checkBundle('var __DEV__=true;'));
  assert.throws(() => checkBundle('var __DEV__=false;'));
  assert.throws(() => checkBundle(''));
  const wrapper =
    'distributionUrl=https\\://services.gradle.org/distributions/gradle-9.4.1-bin.zip\n';
  assert.match(pinWrapper(wrapper), /distributionSha256Sum=/);
  assert.equal(pinWrapper(pinWrapper(wrapper)), pinWrapper(wrapper));
  assert.throws(() => pinWrapper(wrapper.replace('9.4.1', '9.5.0')));
});

test('main Expo Go card selects first branch, validates OTA bundle, and skips stale main', () => {
  assert.equal(
    selectCardBranch(
      [{ name: 'expo-go-preview', updates: [] }],
      'all',
      () => 'expo-go-preview-11111111-2222-4333-8444-555555555555',
    ),
    'expo-go-preview',
  );
  assert.equal(
    selectCardBranch(
      [],
      'all',
      () => 'expo-go-preview-11111111-2222-4333-8444-555555555555',
    ),
    'expo-go-preview-11111111-2222-4333-8444-555555555555',
  );
  assert.throws(
    () => selectCardBranch([{ name: 'other-branch', updates: [] }], 'all'),
    /ordering is unverified/,
  );
  assert.throws(() => selectCardBranch([], 'android'), /platform all/);

  const head = 'c'.repeat(40);
  const validUpdates = [
    {
      platform: 'android',
      id: '11111111-2222-4333-8444-555555555551',
      group: '11111111-2222-4333-8444-555555555550',
      runtime: { version: 'exposdk:58.0.0' },
      gitCommitHash: head,
      isGitWorkingTreeDirty: false,
    },
    {
      platform: 'ios',
      id: '11111111-2222-4333-8444-555555555552',
      group: '11111111-2222-4333-8444-555555555550',
      runtime: { version: 'exposdk:58.0.0' },
      gitCommitHash: head,
      isGitWorkingTreeDirty: false,
    },
  ];
  const verified = verifyCardLaunch(
    [{ name: 'expo-go-preview', updates: validUpdates }],
    'expo-go-preview',
    'all',
    '58.0.0',
    head,
  );
  assert.equal(verified.length, 2);
  assert.match(
    formatMainCardSummary({
      head,
      branch: 'expo-go-preview',
      updates: verified,
      unchanged: false,
    }),
    /TNYX Projects card aligned with main/,
  );
  assert.throws(() =>
    verifyCardLaunch(
      [{ name: 'other-branch', updates: validUpdates }],
      'expo-go-preview',
      'all',
      '58.0.0',
      head,
    ),
  );

  const dir = mkdtempSync(join(tmpdir(), 'tnyx-card-'));
  try {
    mkdirSync(join(dir, 'bundles'), { recursive: true });
    mkdirSync(join(dir, 'assets'), { recursive: true });
    writeFileSync(join(dir, 'bundles/android.js'), 'var a=1;');
    writeFileSync(join(dir, 'bundles/ios.js'), 'var i=1;');
    writeFileSync(join(dir, 'assets/shared.png'), 'synthetic asset');
    writeFileSync(
      join(dir, 'metadata.json'),
      JSON.stringify({
        fileMetadata: {
          android: {
            bundle: 'bundles/android.js',
            assets: [{ path: 'assets/shared.png' }],
          },
          ios: {
            bundle: 'bundles/ios.js',
            assets: [{ path: 'assets/shared.png' }],
          },
        },
      }),
    );
    verifyOtaBundle(dir, 'all');
    recordPreparedCard(dir, head, '58.0.0', project, (_bin, args) =>
      args[0] === 'rev-parse' ? head : '',
    );
    requirePreparedCard(dir, head, '58.0.0', project);
    assert.throws(() =>
      requirePreparedCard(dir, head, '58.0.0', {
        ...project,
        EXPO_OWNER: 'other',
      }),
    );
    assert.throws(() =>
      requirePreparedCard(dir, 'd'.repeat(40), '58.0.0', project),
    );
    writeFileSync(join(dir, 'bundles/android.js'), 'tampered');
    assert.throws(
      () => requirePreparedCard(dir, head, '58.0.0', project),
      /hashes changed/,
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }

  const gitStub =
    (remoteSha, dirty = '') =>
    (_bin, args) => {
      if (args[0] === 'rev-parse') return head;
      if (args[0] === 'status') return dirty;
      if (args[0] === 'remote') return 'https://github.com/im-tnyx/Tnyx.git';
      if (args[0] === 'ls-remote') return `${remoteSha}\trefs/heads/main`;
      return '';
    };
  assert.equal(verifyMainSource(head, gitStub(head), {}), head);
  assert.throws(
    () => verifyMainSource(head, gitStub('d'.repeat(40)), {}),
    (err) => err.code === 'STALE_MAIN',
  );
  assert.throws(() => verifyMainSource(head, gitStub(head, 'M a.txt'), {}));
});

test('publication coordination denies card ordering and channel conflicts', () => {
  requireManualCardCompatibility([
    { name: 'tnyx-preview' },
    { name: 'pr-draft-12' },
  ]);
  assert.throws(
    () => requireManualCardCompatibility([{ name: 'expo-go-preview' }]),
    /blocked/,
  );
  assert.throws(
    () => requireManualCardCompatibility([{ name: 'production' }]),
    /Unknown/,
  );
  assert.throws(
    () =>
      requireManualCardCompatibility([
        { name: 'pr-draft-12' },
        { name: 'pr-draft-12' },
      ]),
    /Ambiguous/,
  );
  assert.throws(() => requireManualCardCompatibility(null));
  const branch = 'expo-go-preview';
  const channel = (name, id) => ({
    name,
    branchMapping: JSON.stringify({
      version: 0,
      data: id ? [{ branchId: id }] : [],
    }),
    updateBranches: [],
  });
  requireCardChannelIsolation([channel('tnyx-preview')], branch, 'card-id');
  assert.throws(() =>
    requireCardChannelIsolation(
      [channel('production', 'card-id')],
      branch,
      'card-id',
    ),
  );
  assert.throws(() => requireCardChannelIsolation([channel(branch)], branch));
  assert.throws(() =>
    requireCardChannelIsolation([channel('a'), channel('a')], branch),
  );
  assert.throws(() =>
    requireCardChannelIsolation(
      [{ name: 'a', branchMapping: 'invalid', updateBranches: [] }],
      branch,
    ),
  );
});

test('main-card publisher checks hosted identity, freshness and post-publication ordering', async () => {
  const previous = { ...process.env };
  const dir = mkdtempSync(join(tmpdir(), 'tnyx-card-publish-'));
  const head = 'c'.repeat(40);
  const branch = 'expo-go-preview-11111111-2222-4333-8444-555555555555';
  const updates = ['android', 'ios'].map((platform, index) => ({
    platform,
    id: `11111111-2222-4333-8444-55555555555${index + 1}`,
    group: '11111111-2222-4333-8444-555555555550',
    runtime: { version: 'exposdk:58.0.0' },
    gitCommitHash: head,
    isGitWorkingTreeDirty: false,
  }));
  try {
    Object.assign(process.env, project);
    mkdirSync(join(dir, 'bundles'));
    writeFileSync(join(dir, 'bundles/android.js'), 'android');
    writeFileSync(join(dir, 'bundles/ios.js'), 'ios');
    writeFileSync(
      join(dir, 'metadata.json'),
      JSON.stringify({
        fileMetadata: {
          android: { bundle: 'bundles/android.js', assets: [] },
          ios: { bundle: 'bundles/ios.js', assets: [] },
        },
      }),
    );
    recordPreparedCard(dir, head, '58.0.0', project, (_bin, args) =>
      args[0] === 'rev-parse' ? head : '',
    );
    const run = async ({
      failHosted = false,
      postHosted = false,
      stale = false,
      drift = false,
      badReceipt = false,
      mapped = false,
      postMapped = false,
    } = {}) => {
      let published = false;
      let sourceChecks = 0;
      let hostedChecks = 0;
      const execute = (_bin, args) => {
        if (args[0] === 'branch:list')
          return JSON.stringify(
            published
              ? drift
                ? [
                    { name: 'tnyx-preview', id: 'ready-id', updates: [] },
                    { name: branch, id: 'card-id', updates },
                  ]
                : [
                    {
                      name: branch,
                      id: 'card-id',
                      updates: badReceipt ? [] : updates,
                    },
                  ]
              : [],
          );
        if (args[0] === 'channel:list')
          return JSON.stringify({
            currentPage:
              mapped || (postMapped && published)
                ? [
                    {
                      name: 'production',
                      branchMapping: JSON.stringify({
                        version: 0,
                        data: [{ branchId: 'card-id' }],
                      }),
                      updateBranches: [{ name: branch, id: 'card-id' }],
                    },
                  ]
                : [],
          });
        throw Error('Unexpected mocked command');
      };
      const options = {
        execute,
        cliExists: () => true,
        freshBranch: () => branch,
        verifySource: () => {
          sourceChecks++;
          if (stale && sourceChecks > 1) throw Error('STALE_MAIN');
          return head;
        },
        readConfig: () => ({ config: { sdkVersion: '58.0.0' } }),
        verifyProject: async () => {
          hostedChecks++;
          if (failHosted || (postHosted && hostedChecks > 1))
            throw Error('hosted mismatch');
        },
        token: 'synthetic-token',
        spawn: () => {
          published = true;
          return { status: 0 };
        },
      };
      try {
        const result = await publishMainCard(dir, head, options);
        return { result, published, sourceChecks, hostedChecks };
      } catch (error) {
        return { error, published, sourceChecks, hostedChecks };
      }
    };
    const success = await run();
    assert.equal(success.result.branch, branch);
    assert.equal(success.hostedChecks, 2);
    assert.equal(success.sourceChecks, 3);
    for (const scenario of [
      { failHosted: true, published: false },
      { stale: true, published: false },
      { mapped: true, published: false },
      { postMapped: true, published: true },
      { postHosted: true, published: true },
      { drift: true, published: true },
      { badReceipt: true, published: true },
    ]) {
      const outcome = await run(scenario);
      assert(outcome.error);
      assert.equal(outcome.published, scenario.published);
    }
  } finally {
    rmSync(dir, { recursive: true, force: true });
    for (const key of Object.keys(process.env))
      if (!(key in previous)) delete process.env[key];
    Object.assign(process.env, previous);
  }
});

test('codespaces_stop shuts down only verified dedicated Codespace and reports terminal states', async () => {
  const space = (state) => ({
    name: 'example-space',
    id: 123,
    state,
    repository: { id: 1496080772, full_name: 'im-tnyx/Tnyx' },
    owner: { login: 'im-tnyx', id: 271889561 },
  });
  const noWait = async () => {};

  const already = await stopDedicatedPreview(
    'example-space',
    '123',
    async () => space('Shutdown'),
    noWait,
  );
  assert.equal(already, 'ALREADY_STOPPED');

  const states = ['Available', 'ShuttingDown', 'Shutdown'];
  const calls = [];
  const stopped = await stopDedicatedPreview(
    'example-space',
    '123',
    async (method, path) => {
      calls.push([method, path]);
      if (method === 'POST') return null;
      return space(states.shift());
    },
    noWait,
  );
  assert.equal(stopped, 'STOPPED');
  assert.deepEqual(calls, [
    ['GET', '/user/codespaces/example-space'],
    ['POST', '/user/codespaces/example-space/stop'],
    ['GET', '/user/codespaces/example-space'],
    ['GET', '/user/codespaces/example-space'],
  ]);

  await assert.rejects(
    () =>
      stopDedicatedPreview(
        'false',
        'false',
        async () => space('Available'),
        noWait,
      ),
    /STOP_IDENTITY_DENIED/,
  );
  await assert.rejects(
    () =>
      stopDedicatedPreview(
        'example-space',
        '123',
        async () => ({ ...space('Available'), id: 999 }),
        noWait,
      ),
    /STOP_IDENTITY_DENIED/,
  );
  await assert.rejects(
    () =>
      stopDedicatedPreview(
        'example-space',
        '123',
        async () => space('Created'),
        noWait,
      ),
    /STOP_STATE_UNSUPPORTED/,
  );
  await assert.rejects(
    () =>
      stopDedicatedPreview(
        'example-space',
        '123',
        async () => space('Available'),
        noWait,
        2,
      ),
    /STOP_TIMEOUT/,
  );
});

test('draft_update enforces Draft PR admission, source scope, channel isolation, and artifact matching', () => {
  const head = 'a'.repeat(40);
  const base = 'b'.repeat(40);
  const pr = {
    number: 12,
    state: 'open',
    draft: true,
    user: { login: 'im-tnyx', id: 271889561 },
    head: { repo: { id: 1496080772 }, ref: 'feat/demo', sha: head },
    base: { repo: { id: 1496080772 }, ref: 'main', sha: base },
  };
  const compare = (files) => ({
    status: 'ahead',
    total_commits: 1,
    base_commit: { sha: base },
    merge_base_commit: { sha: base },
    behind_by: 0,
    ahead_by: 1,
    files: files.map((filename) => ({ filename })),
  });
  const stub = (prObj, files) => (endpoint) => {
    if (endpoint === 'pulls/12') return prObj;
    if (endpoint === `compare/${base}...${head}?per_page=100`) {
      return compare(files);
    }
    throw new Error(`Unexpected endpoint: ${endpoint}`);
  };

  assert.equal(draftBranch('12'), 'pr-draft-12');
  assert.throws(() => draftBranch('0'));
  assert.deepEqual(
    selectDraftPreview(
      '12',
      stub(pr, [
        'apps/mobile/src/app/index.tsx',
        'docs/development/mobile-builds.md',
      ]),
      head,
      base,
    ),
    { head, base },
  );
  assert.throws(
    () =>
      selectDraftPreview(
        '12',
        stub({ ...pr, draft: false }, ['apps/mobile/src/app/index.tsx']),
      ),
    /Draft PR/,
  );
  assert.throws(
    () =>
      selectDraftPreview(
        '12',
        stub(pr, ['apps/mobile/package.json']),
        head,
        base,
      ),
    /source\/docs-only PR/,
  );
  assert.throws(
    () =>
      selectDraftPreview(
        '12',
        stub(pr, ['.github/workflows/eas-preview.yml']),
        head,
        base,
      ),
    /source\/docs-only PR/,
  );

  const safeChannels = [
    {
      name: 'preview',
      branchMapping: JSON.stringify({
        version: 0,
        data: [{ branchId: 'branch-preview' }],
      }),
      updateBranches: [{ id: 'branch-preview', name: 'tnyx-preview' }],
    },
  ];
  assert.doesNotThrow(() =>
    assertUnmapped(safeChannels, 'pr-draft-12', 'branch-draft-12'),
  );
  assert.throws(
    () =>
      assertUnmapped(
        [
          ...safeChannels,
          {
            name: 'production',
            branchMapping: JSON.stringify({
              version: 0,
              data: [{ branchId: 'branch-draft-12' }],
            }),
            updateBranches: [{ id: 'branch-draft-12', name: 'tnyx-prod' }],
          },
        ],
        'pr-draft-12',
        'branch-draft-12',
      ),
    /maps to isolated branch pr-draft-12/,
  );

  requireIsolation('eas', 'pr-draft-12', 'before', (_eas, cmd) =>
    cmd === 'branch:list' ? [] : safeChannels,
  );
  assert.throws(
    () =>
      requireIsolation('eas', 'pr-draft-12', 'after', (_eas, cmd) =>
        cmd === 'branch:list' ? [] : safeChannels,
      ),
    /DRAFT_POST_PUBLISH_ISOLATION_FAILED/,
  );

  const dir = mkdtempSync(join(tmpdir(), 'tnyx-draft-'));
  try {
    mkdirSync(join(dir, 'bundles'), { recursive: true });
    writeFileSync(join(dir, 'bundles/android.js'), 'var a=1;');
    writeFileSync(join(dir, 'bundles/ios.js'), 'var i=1;');
    writeFileSync(
      join(dir, 'metadata.json'),
      JSON.stringify({
        fileMetadata: {
          android: { bundle: 'bundles/android.js', assets: [] },
          ios: { bundle: 'bundles/ios.js', assets: [] },
        },
      }),
    );
    writeFileSync(
      join(dir, 'source.json'),
      JSON.stringify({
        prNumber: '12',
        head,
        platform: 'all',
        sdkVersion: '58.0.0',
        runtimeVersion: 'exposdk:58.0.0',
        projectId: '287259f6-edaf-4209-bf57-a851848da063',
      }),
    );
    const source = requireDraftBundle(
      dir,
      '12',
      head,
      'all',
      '287259f6-edaf-4209-bf57-a851848da063',
    );
    assert.equal(source.runtimeVersion, 'exposdk:58.0.0');
    assert.throws(() =>
      requireDraftBundle(
        dir,
        '13',
        head,
        'all',
        '287259f6-edaf-4209-bf57-a851848da063',
      ),
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }

  const u = (platform) => ({
    platform,
    branch: 'pr-draft-12',
    gitCommitHash: base,
    runtimeVersion: 'exposdk:58.0.0',
    id: '11111111-2222-4333-8444-555555555555',
    group: 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee',
  });
  assert.match(
    formatDraftSummary(
      [u('android'), u('ios')],
      '12',
      head,
      'all',
      'exposdk:58.0.0',
      base,
    ),
    /isolated EAS branch `pr-draft-12`/,
  );
  assert.throws(() =>
    formatDraftSummary(
      [u('android')],
      '12',
      head,
      'all',
      'exposdk:58.0.0',
      base,
    ),
  );
});

test('Android QA APK source selector admits main or non-behind owner PR with ephemeral signing only', () => {
  const mainSha = 'b'.repeat(40);
  const prHead = 'a'.repeat(40);
  const dispatch = {
    GITHUB_REPOSITORY: 'im-tnyx/Tnyx',
    GITHUB_REPOSITORY_ID: '1496080772',
    GITHUB_REPOSITORY_OWNER_ID: '271889561',
    GITHUB_REF: 'refs/heads/main',
    GITHUB_EVENT_NAME: 'workflow_dispatch',
    GITHUB_ACTOR: 'im-tnyx',
    GITHUB_ACTOR_ID: '271889561',
    GITHUB_TRIGGERING_ACTOR: 'im-tnyx',
    GITHUB_RUN_ATTEMPT: '1',
    GITHUB_SHA: mainSha,
    GITHUB_WORKFLOW_SHA: mainSha,
    GITHUB_WORKFLOW_REF: 'im-tnyx/Tnyx/.github/workflows/mobile-qa-build.yml@refs/heads/main',
    GITHUB_RUN_ID: '123',
    QA_PLATFORM: 'android',
    QA_MODE: 'build',
  };
  const pr = {
    number: 19,
    state: 'open',
    draft: true,
    user: { login: 'im-tnyx', id: 271889561 },
    head: { repo: { id: 1496080772 }, ref: 'feat/qa-demo', sha: prHead },
    base: { repo: { id: 1496080772 }, ref: 'main', sha: mainSha },
  };
  const api =
    (override = {}) =>
    (endpoint) => {
      if (endpoint === 'git/ref/heads/main') {
        return {
          ref: 'refs/heads/main',
          object: { type: 'commit', sha: override.mainSha ?? mainSha },
        };
      }
      if (endpoint === 'pulls/19') return override.pr ?? pr;
      if (endpoint === `compare/${mainSha}...${prHead}?per_page=1`) {
        return (
          override.compare ?? {
            base_commit: { sha: mainSha },
            merge_base_commit: { sha: mainSha },
            status: 'ahead',
            behind_by: 0,
            ahead_by: 2,
          }
        );
      }
      throw new Error(`Unexpected endpoint: ${endpoint}`);
    };

  assert.deepEqual(
    selectQaSource(
      { ...dispatch, QA_SOURCE: 'main', QA_SIGNING: 'persistent-test' },
      api(),
    ),
    {
      source: 'main',
      signing: 'persistent-test',
      head: mainSha,
      base: mainSha,
      prNumber: '',
    },
  );
  assert.throws(
    () =>
      selectQaSource(
        {
          ...dispatch,
          QA_SOURCE: 'main',
          QA_SIGNING: 'ephemeral',
          QA_PR_NUMBER: '19',
        },
        api(),
      ),
    /pr_number/,
  );
  assert.deepEqual(
    selectQaSource(
      {
        ...dispatch,
        QA_SOURCE: 'pr',
        QA_SIGNING: 'ephemeral',
        QA_PR_NUMBER: '19',
        QA_EXPECTED_SHA: prHead,
      },
      api(),
    ),
    {
      source: 'pr',
      signing: 'ephemeral',
      head: prHead,
      base: mainSha,
      prNumber: '19',
    },
  );
  assert.throws(
    () =>
      selectQaSource(
        {
          ...dispatch,
          QA_SOURCE: 'pr',
          QA_SIGNING: 'persistent-test',
          QA_PR_NUMBER: '19',
        },
        api(),
      ),
    /Persistent test signing is restricted to main/,
  );
  assert.throws(
    () =>
      selectQaSource(
        {
          ...dispatch,
          QA_SOURCE: 'pr',
          QA_SIGNING: 'ephemeral',
          QA_PR_NUMBER: '19',
          QA_EXPECTED_SHA: prHead,
        },
        api({
          compare: {
            base_commit: { sha: mainSha },
            merge_base_commit: { sha: mainSha },
            status: 'diverged',
            behind_by: 1,
            ahead_by: 1,
          },
        }),
      ),
    /no behind commits/,
  );
  assert.throws(
    () =>
      selectQaSource(
        {
          ...dispatch,
          QA_SOURCE: 'pr',
          QA_SIGNING: 'ephemeral',
          QA_PR_NUMBER: '19',
          QA_EXPECTED_SHA: 'c'.repeat(40),
        },
        api(),
      ),
    /expected_sha/,
  );
});

test('Live verifies target identity and availability before remote execution', async () => {
  const metadata = (state) => ({
    name: 'example-space',
    id: 123,
    state,
    repository: { id: 1496080772, full_name: 'im-tnyx/Tnyx' },
    owner: { login: 'im-tnyx', id: 271889561 },
  });
  const pause = async () => {};
  const calls = [];
  const states = ['Shutdown', 'Starting', 'Available'];
  assert.equal(
    await ensureDedicatedPreviewAvailable(
      'example-space',
      '123',
      async (method, path) => {
        calls.push([method, path]);
        return method === 'GET' ? metadata(states.shift()) : null;
      },
      pause,
    ),
    'AVAILABLE',
  );
  assert.deepEqual(calls, [
    ['GET', '/user/codespaces/example-space'],
    ['POST', '/user/codespaces/example-space/start'],
    ['GET', '/user/codespaces/example-space'],
    ['GET', '/user/codespaces/example-space'],
  ]);
  for (const initial of ['Available', 'Starting']) {
    const seen = [];
    const states = [initial, 'Available'];
    await ensureDedicatedPreviewAvailable(
      'example-space',
      '123',
      async (method) => {
        seen.push(method);
        return metadata(states.shift());
      },
      pause,
    );
    assert(!seen.includes('POST'));
  }
  await assert.rejects(
    () =>
      ensureDedicatedPreviewAvailable(
        'false',
        '123',
        async () => assert.fail('invalid target must not call API'),
        pause,
      ),
    /WAKE_IDENTITY_DENIED/,
  );
  let reads = 0;
  await assert.rejects(
    () =>
      ensureDedicatedPreviewAvailable(
        'example-space',
        '123',
        async (method) => {
          assert.equal(method, 'GET');
          return { ...metadata('Available'), id: 999 };
        },
        pause,
      ),
    /WAKE_IDENTITY_DENIED/,
  );
  await assert.rejects(
    () =>
      ensureDedicatedPreviewAvailable(
        'example-space',
        '123',
        async (method) => {
          assert.equal(method, 'GET');
          reads++;
          return metadata(reads === 1 ? 'Starting' : 'Rebuilding');
        },
        pause,
      ),
    /WAKE_STATE_CHANGED/,
  );
  await assert.rejects(
    () =>
      ensureDedicatedPreviewAvailable(
        'example-space',
        '123',
        async (method) => {
          assert.equal(method, 'GET');
          return metadata('Starting');
        },
        pause,
        2,
      ),
    /WAKE_TIMEOUT/,
  );
  await assert.rejects(
    () =>
      ensureDedicatedPreviewAvailable(
        'example-space',
        '123',
        async (method) => {
          assert.equal(method, 'GET');
          return metadata('ShuttingDown');
        },
        pause,
      ),
    /WAKE_STATE_UNSUPPORTED/,
  );
  await assert.rejects(
    () =>
      ensureDedicatedPreviewAvailable(
        'example-space',
        '123',
        async () => {
          throw Error('API unavailable');
        },
        pause,
      ),
    /API unavailable/,
  );
});

test('Draft admission rejects head races and renames crossing the source boundary', () => {
  const head = 'a'.repeat(40),
    base = 'b'.repeat(40);
  const pr = (sha = head) => ({
    number: 12,
    state: 'open',
    draft: true,
    user: { login: 'im-tnyx', id: 271889561 },
    head: { repo: { id: 1496080772 }, ref: 'feat/demo', sha },
    base: { repo: { id: 1496080772 }, ref: 'main', sha: base },
  });
  const api = (files, moved = false) => {
    let reads = 0;
    return (path) =>
      path === 'pulls/12'
        ? pr(++reads > 1 && moved ? 'c'.repeat(40) : head)
        : {
            status: 'ahead',
            total_commits: 1,
            base_commit: { sha: base },
            merge_base_commit: { sha: base },
            behind_by: 0,
            ahead_by: 1,
            files,
          };
  };
  const source = 'apps/mobile/src/app/index.tsx';
  assert.throws(
    () =>
      selectDraftPreview('12', api([{ filename: source }], true), head, base),
    /changed during admission/,
  );
  for (const previous_filename of [
    'package.json',
    'pnpm-lock.yaml',
    '.github/workflows/mobile.yml',
    undefined,
  ]) {
    assert.throws(
      () =>
        selectDraftPreview(
          '12',
          api([{ status: 'renamed', filename: source, previous_filename }]),
        ),
      /source\/docs-only/,
    );
  }
  assert.deepEqual(
    selectDraftPreview(
      '12',
      api([
        {
          status: 'renamed',
          filename: source,
          previous_filename: 'apps/mobile/src/app/old.tsx',
        },
      ]),
    ),
    { head, base },
  );
  assert.throws(
    () =>
      selectDraftPreview(
        '12',
        api([{ status: 'removed', filename: 'package.json' }]),
      ),
    /source\/docs-only/,
  );
});

test('Draft OTA reports PR bundle provenance separately from actual publisher Git metadata', () => {
  const head = 'a'.repeat(40),
    publisher = 'b'.repeat(40);
  const updates = ['android', 'ios'].map((platform, i) => ({
    platform,
    branch: 'pr-draft-12',
    gitCommitHash: publisher,
    runtimeVersion: 'exposdk:58.0.0',
    id: `11111111-2222-4333-8444-55555555555${i}`,
    group: 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee',
  }));
  const summary = formatDraftSummary(
    updates,
    '12',
    head,
    'all',
    'exposdk:58.0.0',
    publisher,
  );
  assert(summary.includes(`bundle source \`${head}\``));
  assert(summary.includes(`EAS Git metadata: \`${publisher}\``));
  assert.throws(
    () => formatDraftSummary(updates, '12', head, 'all', 'exposdk:58.0.0'),
    /verification failed/,
  );
  for (const gitCommitHash of [head, 'c'.repeat(40), null]) {
    assert.throws(
      () =>
        formatDraftSummary(
          updates.map((u) => ({ ...u, gitCommitHash })),
          '12',
          head,
          'all',
          'exposdk:58.0.0',
          publisher,
        ),
      /verification failed/,
    );
  }
});

test('Ready PR admission binds owner, Ready state and exact current base/head', () => {
  const head = 'a'.repeat(40),
    base = 'b'.repeat(40);
  const pr = {
    number: 12,
    state: 'open',
    draft: false,
    user: { login: 'im-tnyx', id: 271889561 },
    head: { repo: { id: 1496080772 }, ref: 'feat/ready', sha: head },
    base: { repo: { id: 1496080772 }, ref: 'main', sha: base },
  };
  const compare = {
    base_commit: { sha: base },
    merge_base_commit: { sha: base },
    status: 'ahead',
    behind_by: 0,
    ahead_by: 1,
    total_commits: 1,
    files: [{ filename: 'apps/mobile/src/app/index.tsx' }],
  };
  const api =
    (selected = pr, comparison = compare) =>
    (endpoint) =>
      endpoint === 'pulls/12' ? selected : comparison;
  assert.deepEqual(
    selectOtaPreview('12', 'publish_update', api(), head, base, base),
    { head, base },
  );
  for (const bad of [
    { draft: true },
    { state: 'closed' },
    { user: { login: 'other' } },
    { head: { ...pr.head, repo: { id: 1 } } },
    { base: { ...pr.base, sha: 'c'.repeat(40) } },
  ]) {
    assert.throws(() =>
      selectOtaPreview(
        '12',
        'publish_update',
        api({ ...pr, ...bad }),
        head,
        base,
        base,
      ),
    );
  }
  assert.throws(() =>
    selectOtaPreview('0', 'publish_update', api(), head, base, base),
  );
  assert.throws(() =>
    selectOtaPreview('12', 'publish_update', api(), 'c'.repeat(40), base, base),
  );
  assert.throws(() =>
    selectOtaPreview('12', 'publish_update', api(), head, base, 'c'.repeat(40)),
  );
  assert.throws(() =>
    selectOtaPreview(
      '12',
      'publish_update',
      api(pr, { ...compare, behind_by: 1 }),
      head,
      base,
      base,
    ),
  );
  assert.throws(() =>
    selectOtaPreview(
      '12',
      'publish_update',
      api(pr, { ...compare, merge_base_commit: { sha: head } }),
      head,
      base,
      base,
    ),
  );
  assert.throws(() =>
    selectOtaPreview('12', 'invalid', api(), head, base, base),
  );
});

test('OTA hosted identity uses only supplied variables and rejects malformed values', () => {
  assert.deepEqual(requireRuntimeProject(project), project);
  for (const changed of [
    { EXPO_OWNER: undefined },
    { EXPO_OWNER: 'Other' },
    { EXPO_SLUG: undefined },
    { EXPO_SLUG: 'bad/slug' },
    { EAS_PROJECT_ID: undefined },
    { EAS_PROJECT_ID: '11111111-2222-3333-4444-555555555555' },
    { EAS_PROJECT_ID: '11111111-2222-4333-8444-55555555555A' },
  ]) {
    assert.throws(() => requireRuntimeProject({ ...project, ...changed }));
  }
  assert.equal(otaBranch('publish_update', '12'), 'tnyx-preview');
  assert.equal(otaBranch('publish_draft_update', '12'), 'pr-draft-12');
  assert.throws(() => otaBranch('update', '12'));
});

test('preview config and authenticated metadata bind to runtime variables', async () => {
  const previous = { ...process.env };
  let resolved;
  try {
    Object.assign(process.env, project, { TNYX_APP_VARIANT: 'preview' });
    resolved = config({ config: { sdkVersion: '58.0.0' } });
  } finally {
    for (const key of Object.keys(process.env))
      if (!(key in previous)) delete process.env[key];
    Object.assign(process.env, previous);
  }
  assert.equal(requirePreviewConfig(resolved, project), resolved);
  for (const changed of [
    { owner: 'other' },
    { slug: 'other' },
    { extra: { eas: { projectId: 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee' } } },
    { android: { package: 'com.tnyx' } },
    { ios: { bundleIdentifier: 'com.tnyx' } },
    { runtimeVersion: { policy: 'fingerprint' } },
    { updates: { url: 'https://u.expo.dev/other' } },
  ])
    assert.throws(() =>
      requirePreviewConfig({ ...resolved, ...changed }, project),
    );
  const metadata = {
    id: project.EAS_PROJECT_ID,
    fullName: `@${project.EXPO_OWNER}/${project.EXPO_SLUG}`,
  };
  assert.deepEqual(requireHostedProjectMetadata(metadata, project), metadata);
  for (const changed of [
    { id: 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee' },
    { fullName: '@other/test-app' },
    { fullName: '@test-owner/other' },
  ])
    assert.throws(() =>
      requireHostedProjectMetadata({ ...metadata, ...changed }, project),
    );
  const request = async (url, options) => {
    assert.equal(url, 'https://api.expo.dev/graphql');
    assert.equal(options.headers.authorization, 'Bearer synthetic-token');
    assert.equal(
      JSON.parse(options.body).variables.appId,
      project.EAS_PROJECT_ID,
    );
    return {
      ok: true,
      json: async () => ({ data: { app: { byId: metadata } } }),
    };
  };
  assert.deepEqual(
    await requireHostedProject(project, 'synthetic-token', request),
    metadata,
  );
  await assert.rejects(requireHostedProject(project, '', request));
  await assert.rejects(
    requireHostedProject(project, 'synthetic-token', async () => ({
      ok: false,
    })),
  );
  await assert.rejects(
    requireHostedProject(project, 'synthetic-token', async () => ({
      ok: true,
      json: async () => ({
        data: { app: { byId: { ...metadata, fullName: '@other/test-app' } } },
      }),
    })),
  );
});

test('trusted OTA workflow wires repository variables without a literal identity pin', () => {
  assert.equal(
    existsSync(new URL('../expo-identity.json', import.meta.url)),
    false,
  );
  const workflow = readFileSync(
    new URL('../../../.github/workflows/eas-preview.yml', import.meta.url),
    'utf8',
  );
  for (const name of ['EXPO_OWNER', 'EXPO_SLUG', 'EAS_PROJECT_ID']) {
    assert.equal(workflow.split(`${name}: \${{ vars.${name} }}`).length - 1, 1);
  }
  for (const [name, output] of [
    ['EXPO_OWNER', 'expo_owner'],
    ['EXPO_SLUG', 'expo_slug'],
    ['EAS_PROJECT_ID', 'project_id'],
  ]) {
    assert.equal(
      workflow.split(`${name}: \${{ needs.admit.outputs.${output} }}`).length -
        1,
      2,
    );
  }
  assert.match(workflow, /node scripts\/mobile\/expo-identity\.mjs emit/);
  assert.equal(
    workflow.split('EXPO_TOKEN: ${{ secrets.EXPO_TOKEN }}').length - 1,
    1,
  );
  const validator = readFileSync(
    new URL('../expo-identity.mjs', import.meta.url),
    'utf8',
  );
  assert.doesNotMatch(validator, /EXPO_OWNER:\s*['"`]/);
  assert.doesNotMatch(validator, /EXPO_SLUG:\s*['"`]/);
  assert.doesNotMatch(validator, /EAS_PROJECT_ID:\s*['"`]/);
});

test('main-card and manual publisher share a non-cancelling job boundary', () => {
  const mobileWorkflow = readFileSync(
    new URL('../../../.github/workflows/mobile.yml', import.meta.url),
    'utf8',
  );
  const manualWorkflow = readFileSync(
    new URL('../../../.github/workflows/eas-preview.yml', import.meta.url),
    'utf8',
  );
  assert.equal(
    mobileWorkflow.split('group: tnyx-expo-publication').length - 1,
    1,
  );
  assert.equal(
    manualWorkflow.split('group: tnyx-expo-publication').length - 1,
    1,
  );
  assert.equal(mobileWorkflow.split('cancel-in-progress: false').length - 1, 1);
  assert.equal(manualWorkflow.split('cancel-in-progress: false').length - 1, 1);
  assert.match(
    mobileWorkflow,
    /EXPO_OWNER: \${{ needs\.check\.outputs\.expo_owner }}/,
  );
  assert.match(
    manualWorkflow,
    /EXPO_OWNER: \${{ needs\.admit\.outputs\.expo_owner }}/,
  );
  assert.match(mobileWorkflow, /node scripts\/mobile\/expo-identity\.mjs emit/);
  assert.match(manualWorkflow, /node scripts\/mobile\/expo-identity\.mjs emit/);
  assert.equal(
    mobileWorkflow.split('EXPO_TOKEN: ${{ secrets.EXPO_TOKEN }}').length - 1,
    1,
  );
  assert.equal(
    manualWorkflow.split('EXPO_TOKEN: ${{ secrets.EXPO_TOKEN }}').length - 1,
    1,
  );
});

test('Ready OTA destination rejects unsafe channel mappings', () => {
  const branch = [{ name: 'tnyx-preview', id: 'branch-ready' }];
  const channel = (name, id) => ({
    name,
    branchMapping: JSON.stringify({ version: 0, data: [{ branchId: id }] }),
  });
  const list = (branches, channels) => (_eas, command) =>
    command === 'branch:list' ? branches : channels;
  requireReadyDestination(
    'eas',
    'before',
    list(branch, [channel('tnyx-preview', 'branch-ready')]),
  );
  requireReadyDestination(
    'eas',
    'after',
    list(branch, [channel('tnyx-preview', 'branch-ready')]),
  );
  const mixed = {
    ...channel('tnyx-preview', 'branch-ready'),
    branchMapping: JSON.stringify({
      version: 0,
      data: [{ branchId: 'branch-ready' }, { branchId: 'branch-other' }],
    }),
  };
  assert.throws(() =>
    requireReadyDestination('eas', 'before', list(branch, [mixed])),
  );
  const inconsistent = {
    ...channel('tnyx-preview', 'branch-other'),
    updateBranches: [{ id: 'branch-ready', name: 'tnyx-preview' }],
  };
  assert.throws(() =>
    requireReadyDestination('eas', 'before', list(branch, [inconsistent])),
  );
  assert.throws(() =>
    requireReadyDestination(
      'eas',
      'after',
      list(branch, [channel('production', 'branch-ready')]),
    ),
  );
  assert.throws(() =>
    requireReadyDestination(
      'eas',
      'after',
      list(branch, [channel('tnyx-preview', 'other')]),
    ),
  );
  assert.throws(() => requireReadyDestination('eas', 'after', list([], [])));
});

test('OTA artifact hashes bind the exact file set and admitted Ready source', () => {
  const dir = mkdtempSync(join(tmpdir(), 'tnyx-ota-test-'));
  const head = 'a'.repeat(40),
    base = 'b'.repeat(40);
  try {
    mkdirSync(join(dir, 'bundles'));
    writeFileSync(join(dir, 'bundles/android.js'), 'bundle');
    writeFileSync(
      join(dir, 'metadata.json'),
      JSON.stringify({
        bundler: 'metro',
        fileMetadata: { android: { bundle: 'bundles/android.js', assets: [] } },
      }),
    );
    writeFileSync(
      join(dir, 'source.json'),
      JSON.stringify({
        prNumber: '12',
        head,
        base,
        operation: 'publish_update',
        branch: 'tnyx-preview',
        platform: 'android',
        sdkVersion: '58.0.0',
        runtimeVersion: 'exposdk:58.0.0',
        projectId: project.EAS_PROJECT_ID,
        owner: project.EXPO_OWNER,
        slug: project.EXPO_SLUG,
      }),
    );
    recordArtifactIntegrity(dir);
    assert.equal(
      requireOtaBundle(
        dir,
        '12',
        head,
        base,
        'publish_update',
        'android',
        project,
      ).head,
      head,
    );
    for (const changed of [
      { EXPO_OWNER: 'other' },
      { EXPO_SLUG: 'other' },
      { EAS_PROJECT_ID: 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee' },
    ]) {
      assert.throws(() =>
        requireOtaBundle(dir, '12', head, base, 'publish_update', 'android', {
          ...project,
          ...changed,
        }),
      );
    }
    assert.throws(() =>
      requireOtaBundle(
        dir,
        '12',
        head,
        base,
        'publish_draft_update',
        'android',
        project,
      ),
    );
    writeFileSync(join(dir, 'bundles/android.js'), 'changed');
    assert.throws(
      () =>
        requireOtaBundle(
          dir,
          '12',
          head,
          base,
          'publish_update',
          'android',
          project,
        ),
      /hashes or paths/,
    );
    writeFileSync(join(dir, 'bundles/android.js'), 'bundle');
    writeFileSync(join(dir, 'eas-update-metadata.json'), '{}');
    assert.throws(() =>
      requireOtaBundle(
        dir,
        '12',
        head,
        base,
        'publish_update',
        'android',
        project,
      ),
    );
    rmSync(join(dir, 'eas-update-metadata.json'));
    symlinkSync('bundles/android.js', join(dir, 'link'));
    assert.throws(() =>
      requireOtaBundle(
        dir,
        '12',
        head,
        base,
        'publish_update',
        'android',
        project,
      ),
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('OTA source tree rejects symlinks and checkout changes', () => {
  const head = 'a'.repeat(40);
  const safe =
    '100644 blob ' + 'b'.repeat(40) + '\tapps/mobile/src/app/index.tsx\0';
  const execute =
    (tree, status = '') =>
    (_bin, args) =>
      args[0] === 'rev-parse' ? head : args[0] === 'status' ? status : tree;
  verifySourceTree('/synthetic', head, execute(safe));
  assert.throws(() =>
    verifySourceTree('/synthetic', head, execute(safe, ' M file')),
  );
  assert.throws(() =>
    verifySourceTree(
      '/synthetic',
      head,
      execute(safe.replace('100644', '120000')),
    ),
  );
  assert.throws(() =>
    verifySourceTree(
      '/synthetic',
      head,
      execute(safe.replace('100644', '160000')),
    ),
  );
});

test('Ready OTA result distinguishes bundle source from trusted publisher metadata', () => {
  const head = 'a'.repeat(40),
    publisher = 'b'.repeat(40);
  const update = {
    platform: 'android',
    branch: 'tnyx-preview',
    gitCommitHash: publisher,
    runtimeVersion: 'exposdk:58.0.0',
    id: '11111111-2222-4333-8444-555555555555',
    group: 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee',
  };
  const ios = {
    ...update,
    platform: 'ios',
    id: '11111111-2222-4333-8444-555555555556',
  };
  const message = `TNYX Ready PR #12 ${head}`;
  assert.doesNotThrow(() =>
    verifyPublishedOta(
      [update, ios],
      [
        { ...ios, message },
        { ...update, message },
      ],
      message,
    ),
  );
  assert.throws(() =>
    verifyPublishedOta([update], [{ ...update, id: ios.id, message }], message),
  );
  assert.throws(() =>
    verifyPublishedOta([update], [{ ...update, message: 'other' }], message),
  );
  assert.throws(() =>
    formatOtaSummary(
      [update, { ...ios, group: 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeef' }],
      '12',
      head,
      'all',
      'exposdk:58.0.0',
      publisher,
      'publish_update',
    ),
  );
  const summary = formatOtaSummary(
    [update],
    '12',
    head,
    'android',
    'exposdk:58.0.0',
    publisher,
    'publish_update',
  );
  assert(summary.includes(`bundle source \`${head}\``));
  assert(summary.includes(`EAS Git metadata: \`${publisher}\``));
  assert.throws(() =>
    formatOtaSummary(
      [{ ...update, branch: 'production' }],
      '12',
      head,
      'android',
      'exposdk:58.0.0',
      publisher,
      'publish_update',
    ),
  );
});

test('failed or ambiguous external OTA publication never allows a blind retry', () => {
  assert.doesNotThrow(() =>
    requirePublicationExit({ status: 0 }, 'pr-draft-12'),
  );
  for (const result of [
    { status: 1 },
    { status: null },
    { error: new Error('timeout') },
  ]) {
    assert.throws(
      () => requirePublicationExit(result, 'pr-draft-12'),
      /outcome is unknown.*before any retry/,
    );
  }
});
