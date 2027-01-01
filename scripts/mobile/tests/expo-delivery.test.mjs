import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import {
  cardProject,
  requireCloudEnvironment,
  requireUpdateEnvironment,
  requireHostedProjectMetadata,
  resolveDeliveryIdentity,
} from '../expo-identity.mjs';
import { selectPreviewSource } from '../preview-source.mjs';
import { inspectDownload, verifyBuilds } from '../eas.mjs';
import {
  inspectMainBranchInventory,
  mainPreviewQrLinks,
  publishMainCard,
  selectCardBranch,
} from '../main-card.mjs';
import { assertUnmapped } from '../draft-preview.mjs';
import { requireManualCardCompatibility } from '../publication-coordination.mjs';

const main = '1'.repeat(40),
  head = '2'.repeat(40);

test('Codespaces workflow and Stop CLI consume the canonical identity variables', () => {
  const workflow = readFileSync(
    new URL('../../../.github/workflows/expo-pr-preview.yml', import.meta.url),
    'utf8',
  );
  const stop = readFileSync(
    new URL('../../codespaces/stop-preview.mjs', import.meta.url),
    'utf8',
  );
  for (const suffix of ['', '_ID']) {
    const name = `TNYX_PREVIEW_CODESPACE${suffix}`;
    assert.ok(workflow.includes(`vars.${name}`));
    assert.ok(workflow.includes(`${name}:`));
    assert.ok(stop.includes(`process.env.${name}`));
  }
});
const project = {
  EXPO_OWNER: 'test-owner',
  EXPO_SLUG: 'test-app',
  EAS_PROJECT_ID: '12345678-1234-4234-8234-123456789abc',
};
test('disabled Main publisher returns before any credentialed operation', async () => {
  const forbidden = () =>
    assert.fail('disabled publisher invoked an operation');
  const result = await publishMainCard('/unused', 'a'.repeat(40), {
    delivery: { mode: 'disabled', primary: project, card: null },
    execute: forbidden,
    spawn: forbidden,
    verifySource: forbidden,
    verifyProject: forbidden,
    readConfig: forbidden,
    cliExists: forbidden,
  });
  assert.deepEqual(result, { mode: 'disabled', skipped: true });
});
test('Main inventory detects ambiguity independent of branch order', () => {
  const row = (name, id) => ({ name, id, updates: [] });
  const main = row('expo-go-preview', '12345678-1234-4234-8234-123456789abc');
  const ready = row('tnyx-preview', '12345678-1234-4234-8234-123456789abd');
  const draft = row('pr-draft-7', '12345678-1234-4234-8234-123456789abe');
  assert.deepEqual(
    inspectMainBranchInventory([ready, draft, main], 'shared'),
    main,
  );
  assert.equal(inspectMainBranchInventory([ready], 'shared'), null);
  assert.deepEqual(inspectMainBranchInventory([main], 'dedicated'), main);
  assert.throws(() => inspectMainBranchInventory([ready, main], 'dedicated'));
  assert.throws(() =>
    inspectMainBranchInventory([main, { ...main }], 'shared'),
  );
  assert.throws(() =>
    inspectMainBranchInventory([main, { ...draft, id: main.id }], 'shared'),
  );
  assert.throws(() =>
    inspectMainBranchInventory(
      [
        main,
        {
          ...draft,
          name: 'expo-go-preview-12345678-1234-4234-8234-123456789abe',
        },
      ],
      'shared',
    ),
  );
  for (const bad of [
    null,
    {},
    { ...main, id: 'bad' },
    { ...main, updates: null },
  ]) {
    assert.throws(() => inspectMainBranchInventory([bad], 'shared'));
  }
  assert.throws(() => inspectMainBranchInventory([], 'disabled'));
});

test('Main QR URLs use validated project, branch and group identifiers', () => {
  const projectId = '12345678-1234-4234-8234-123456789abc';
  const branchId = '12345678-1234-4234-8234-123456789abd';
  const groupId = '12345678-1234-4234-8234-123456789abe';
  const links = mainPreviewQrLinks(projectId, branchId, groupId);
  const branch = new URL(links.branch);
  const group = new URL(links.group);
  assert.equal(
    branch.origin + branch.pathname,
    'https://qr.expo.dev/eas-update',
  );
  assert.equal(branch.searchParams.get('projectId'), projectId);
  assert.equal(branch.searchParams.get('branchId'), branchId);
  assert.equal(group.searchParams.get('groupId'), groupId);
  assert.throws(() => mainPreviewQrLinks(projectId, '../branch', groupId));
});
test('delivery identity resolves explicit and legacy modes without changing publisher admission', () => {
  const same = {
    EXPO_CARD_SLUG: project.EXPO_SLUG,
    EAS_CARD_PROJECT_ID: project.EAS_PROJECT_ID,
  };
  const other = {
    EXPO_CARD_SLUG: 'other-app',
    EAS_CARD_PROJECT_ID: '12345678-1234-4234-8234-123456789abd',
  };
  const resolveMode = (mode, fields = {}) =>
    resolveDeliveryIdentity({
      ...project,
      ...fields,
      EXPO_MAIN_CARD_MODE: mode,
    });
  for (const fields of [{}, same]) {
    assert.deepEqual(resolveMode('shared', fields), {
      mode: 'shared',
      primary: project,
      card: project,
    });
  }
  assert.deepEqual(resolveMode('dedicated', other), {
    mode: 'dedicated',
    primary: project,
    card: {
      ...project,
      EXPO_SLUG: other.EXPO_CARD_SLUG,
      EAS_PROJECT_ID: other.EAS_CARD_PROJECT_ID,
    },
  });
  for (const fields of [{}, same, other]) {
    assert.deepEqual(resolveMode('disabled', fields), {
      mode: 'disabled',
      primary: project,
      card: null,
    });
  }
  assert.equal(resolveMode('', other).mode, 'dedicated');
  assert.equal(resolveMode(undefined).mode, 'disabled');
  assert.throws(() => resolveMode('', same));
  assert.throws(() => cardProject({ ...project, ...same }));
  for (const mode of ['shared', 'dedicated', 'disabled', '']) {
    for (const fields of [
      { EXPO_CARD_SLUG: 'other' },
      { EAS_CARD_PROJECT_ID: other.EAS_CARD_PROJECT_ID },
      { ...other, EXPO_CARD_SLUG: 'Bad Slug' },
      { ...other, EAS_CARD_PROJECT_ID: '00000000-0000-0000-0000-000000000000' },
      { ...other, EAS_CARD_PROJECT_ID: project.EAS_PROJECT_ID },
      { ...other, EXPO_CARD_SLUG: project.EXPO_SLUG },
    ])
      assert.throws(() => resolveMode(mode, fields));
  }
  for (const fields of [
    other,
    { ...other, EAS_CARD_PROJECT_ID: project.EAS_PROJECT_ID },
    { ...other, EXPO_CARD_SLUG: project.EXPO_SLUG },
  ]) {
    assert.throws(() => resolveMode('shared', fields));
  }
  for (const fields of [
    {},
    same,
    { ...other, EAS_CARD_PROJECT_ID: project.EAS_PROJECT_ID },
    { ...other, EXPO_CARD_SLUG: project.EXPO_SLUG },
  ]) {
    assert.throws(() => resolveMode('dedicated', fields));
  }
  for (const mode of ['Shared', ' shared', 'off', 1, null])
    assert.throws(() => resolveMode(mode));
  for (const fields of [
    { EXPO_OWNER: '' },
    { EXPO_SLUG: 'BAD SLUG' },
    { EAS_PROJECT_ID: 'not-a-uuid' },
    { EAS_PROJECT_ID: '00000000-0000-0000-0000-000000000000' },
  ])
    assert.throws(() => resolveMode('shared', fields));
  assert.throws(() =>
    requireHostedProjectMetadata(
      { id: project.EAS_PROJECT_ID, fullName: '@wrong/app' },
      project,
    ),
  );
  assert.throws(() =>
    requireHostedProjectMetadata(
      { id: other.EAS_CARD_PROJECT_ID, fullName: '@test-owner/test-app' },
      project,
    ),
  );
});
const env = {
  OPERATION: 'build_preview',
  EXPECTED_HEAD: main,
  PR_NUMBER: '',
  PLATFORM: 'all',
};
test('cloud worker preview identity must match public repository configuration', async () => {
  const values = Object.entries(project).map(([name, value]) => ({
    name,
    value,
    scope: 'PROJECT',
    type: 'STRING',
    visibility: 'PUBLIC',
  }));
  const check = (
    inventory,
    identity,
    shared = [],
    verify = requireCloudEnvironment,
  ) =>
    verify(
      project,
      'fixture',
      async () =>
        new Response(
          JSON.stringify({
            data: {
              app: {
                byId: {
                  id: project.EAS_PROJECT_ID,
                  fullName: '@test-owner/test-app',
                  inventory,
                  identity,
                  ownerAccount: { environmentVariables: shared },
                },
              },
            },
          }),
        ),
    );
  await check(values, values);
  const update = (inventory, identity, shared = []) =>
    check(inventory, identity, shared, requireUpdateEnvironment);
  await update([], []);
  await update(values, values);
  await assert.rejects(check([], []));
  await assert.rejects(update(values.slice(1), values.slice(1)));
  await assert.rejects(
    update(values, [...values.slice(1), { ...values[0], value: 'elsewhere' }]),
  );
  await assert.rejects(update([], [], [values[0]]));
  await assert.rejects(
    update(
      [
        ...values,
        { ...values[0], name: 'TNYX_APP_VARIANT', value: 'production' },
      ],
      values,
    ),
  );
  await assert.rejects(update([...values, values[0]], values));
  await assert.rejects(
    check(
      [...values, { name: 'OTHER', type: 'STRING', visibility: 'SECRET' }],
      values,
    ),
  );
  await assert.rejects(check(values, values, [values[0]]));
  await assert.rejects(check(values, values.slice(1)));
});
const pr = {
  number: 3,
  state: 'open',
  user: { login: 'im-tnyx', id: 271889561 },
  head: { sha: head, ref: 'feat/source', repo: { id: 1496080772 } },
  base: { sha: main, ref: 'main', repo: { id: 1496080772 } },
  draft: true,
};
const compare = {
  files: [{ filename: 'apps/mobile/src/example.ts' }],
  status: 'ahead',
  base_commit: { sha: main },
  merge_base_commit: { sha: main },
  ahead_by: 1,
  behind_by: 0,
  total_commits: 1,
};
test('cloud source never substitutes main for a selected PR and requires exact input', () => {
  const api = (path) => (path.startsWith('compare/') ? compare : pr);
  assert.deepEqual(selectPreviewSource(env, main, api), {
    head: main,
    base: main,
  });
  assert.deepEqual(
    selectPreviewSource(
      { ...env, PR_NUMBER: '3', EXPECTED_HEAD: head },
      main,
      api,
    ),
    { head, base: main },
  );
  for (const change of [
    { PR_NUMBER: '3' },
    { EXPECTED_HEAD: head },
    { EXPECTED_HEAD: '' },
    { PLATFORM: 'device' },
    { OPERATION: 'publish_update' },
  ])
    assert.throws(() => selectPreviewSource({ ...env, ...change }, main, api));
  assert.throws(() =>
    selectPreviewSource(
      { ...env, PR_NUMBER: '3', EXPECTED_HEAD: head },
      main,
      (path) =>
        path.startsWith('compare/')
          ? { ...compare, files: [{ filename: 'apps/mobile/eas.json' }] }
          : pr,
    ),
  );
});
test('card project requires complete distinct repository configuration under the preview owner', () => {
  assert.equal(cardProject(project), null);
  const alt = {
    ...project,
    EXPO_CARD_SLUG: 'card',
    EAS_CARD_PROJECT_ID: '12345678-1234-4234-8234-123456789abd',
  };
  assert.equal(cardProject(alt).EXPO_SLUG, 'card');
  const inventory = [{ name: 'expo-go-preview' }, { name: 'tnyx-preview' }];
  assert.throws(() => requireManualCardCompatibility(inventory));
  requireManualCardCompatibility(inventory, true);
  assert.throws(() =>
    requireManualCardCompatibility(
      [...inventory, { name: 'production' }],
      true,
    ),
  );
  for (const bad of [
    { EAS_CARD_PROJECT_ID: '' },
    { EXPO_CARD_SLUG: project.EXPO_SLUG },
    { EAS_CARD_PROJECT_ID: project.EAS_PROJECT_ID },
  ])
    assert.throws(() => cardProject({ ...alt, ...bad }));
  assert.throws(() =>
    selectCardBranch([
      { name: 'expo-go-preview', updates: [] },
      { name: 'other', updates: [] },
    ]),
  );
});
const build = (platform) => ({
  id:
    platform === 'IOS'
      ? '12345678-1234-4234-8234-123456789abd'
      : '12345678-1234-4234-8234-123456789abc',
  platform,
  gitCommitHash: head,
  status: 'FINISHED',
  buildProfile: 'preview',
  appIdentifier: 'dev.tnyx.preview',
  distribution: 'INTERNAL',
  isForIosSimulator: platform === 'IOS',
  updateChannel: { name: 'tnyx-preview' },
  app: {
    id: project.EAS_PROJECT_ID,
    slug: project.EXPO_SLUG,
    ownerAccount: { name: project.EXPO_OWNER },
  },
  artifacts: { buildUrl: 'https://expo.dev/artifacts/example' },
});
test('completed build readback requires one matching finished artifact per selected platform', () => {
  const a = build('ANDROID'),
    i = build('IOS'),
    expected = { head, project, platform: 'all' };
  assert.equal(verifyBuilds([i, a], expected).length, 2);
  for (const rows of [
    [a],
    [a, a],
    [a, { ...i, status: 'IN_QUEUE' }],
    [a, { ...i, isForIosSimulator: false }],
    [a, { ...i, gitCommitHash: main }],
    [a, { ...i, appIdentifier: 'com.tnyx' }],
    [a, { ...i, artifacts: {} }],
    [a, { ...i, updateChannel: { name: 'production' } }],
  ])
    assert.throws(() => verifyBuilds(rows, expected));
});
test('downloads verify actual bytes across approved credential-free redirects', async () => {
  const urls = [];
  const bytes = Buffer.from('504b03040001', 'hex');
  const result = await inspectDownload(
    'https://expo.dev/artifacts/a',
    'android',
    async (url, options) => {
      assert.equal(options.headers, undefined);
      urls.push(url.hostname);
      return urls.length === 1
        ? new Response(null, {
            status: 302,
            headers: { location: 'https://storage.googleapis.com/a' },
          })
        : new Response(bytes);
    },
  );
  assert.deepEqual(urls, ['expo.dev', 'storage.googleapis.com']);
  assert.equal(result.size, 6);
  assert.match(result.sha256, /^[a-f0-9]{64}$/);
  await assert.rejects(
    inspectDownload('https://example.org/', 'android', () => assert.fail()),
  );
  await assert.rejects(
    inspectDownload(
      'https://expo.dev/a',
      'ios',
      async () => new Response(bytes),
    ),
  );
});
test('draft destination rejects malformed mapping entries and missing linked inventory', () => {
  for (const channel of [
    {
      name: 'production',
      branchMapping: '{"version":0,"data":[{}]}',
      updateBranches: [],
    },
    { name: 'production', branchMapping: '{"version":0,"data":[]}' },
    {
      name: 'pr-draft-3',
      branchMapping: '{"version":0,"data":[]}',
      updateBranches: [],
    },
  ])
    assert.throws(() => assertUnmapped([channel], 'pr-draft-3', 'draft'));
});
test('public interface routes to a reusable publisher and keeps protected Controls independent', () => {
  const read = (name) =>
    readFileSync(
      new URL('../../../.github/workflows/' + name + '.yml', import.meta.url),
      'utf8',
    );
  assert.match(
    read('expo-pr-preview'),
    /uses: .\/.github\/workflows\/eas-preview.yml/,
  );
  assert.match(
    read('expo-pr-preview'),
    /startsWith\(inputs.operation, 'codespaces_'\)/,
  );
  assert.match(read('eas-preview'), /workflow_call:/);
  assert.doesNotMatch(
    read('eas-preview'),
    /workflow_dispatch:|secrets: inherit/,
  );
  assert.match(read('mobile'), /expo-identity.mjs emit-card/);
  const ci = read('mobile');
  const qaExport = ci.slice(
    ci.indexOf('      - name: Validate Android and iOS QA bundles'),
    ci.indexOf('      - name: Prepare main Expo Go Projects card'),
  );
  assert.match(qaExport, /if: steps\.identity\.outputs\.card_project == ''/);
  assert.match(qaExport, /expo export --platform android --platform ios/);
  assert.doesNotMatch(qaExport, /secrets\.|upload-artifact|github\.event_name/);
});
