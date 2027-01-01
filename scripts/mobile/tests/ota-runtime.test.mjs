import test from 'node:test';
import assert from 'node:assert/strict';
import { publishOtaCommand, readEasPages } from '../draft-preview.mjs';

const primary = {
  EXPO_OWNER: 'fixture-owner',
  EXPO_SLUG: 'fixture',
  EAS_PROJECT_ID: '11111111-2222-4333-8444-555555555555',
};
const mainHead = 'a'.repeat(40);
const prHead = 'b'.repeat(40);
const mainId = '11111111-2222-4333-8444-555555555551';
const readyId = '11111111-2222-4333-8444-555555555552';
const draftId = '11111111-2222-4333-8444-555555555553';
const mainGroup = '11111111-2222-4333-8444-555555555554';
const otaGroup = '11111111-2222-4333-8444-555555555556';
const mainRows = ['android', 'ios'].map((platform, i) => ({
  id: `22222222-2222-4222-8222-00000000000${i}`,
  group: mainGroup,
  platform,
  runtime: { version: 'exposdk:58.0.0' },
  gitCommitHash: mainHead,
  isGitWorkingTreeDirty: false,
  actor: { id: 'fixture' },
  branch: { id: mainId, name: 'expo-go-preview' },
}));
const mainView = mainRows.map((u) => ({
  id: u.id,
  group: u.group,
  branch: u.branch.name,
  runtimeVersion: u.runtime.version,
  gitCommitHash: mainHead,
  platform: u.platform,
}));

async function run(operation, mode, options = {}) {
  let writes = 0;
  let summaries = 0;
  let ancestryChecks = 0;
  const authenticated = [];
  const historicalHead = 'd'.repeat(40);
  const selectedRows = options.historical
    ? mainRows.map((row) => ({ ...row, gitCommitHash: historicalHead }))
    : mainRows;
  const selectedView = options.historical
    ? mainView.map((row) => ({ ...row, gitCommitHash: historicalHead }))
    : mainView;
  const card =
    mode === 'shared'
      ? primary
      : mode === 'dedicated'
        ? {
            ...primary,
            EXPO_SLUG: 'card',
            EAS_PROJECT_ID: '11111111-2222-4333-8444-555555555557',
          }
        : null;
  const destination =
    operation === 'publish_update' ? 'tnyx-preview' : 'pr-draft-7';
  const channel = {
    name: 'tnyx-preview',
    branchMapping: JSON.stringify({
      version: 0,
      data: [
        {
          branchId: readyId,
          branchMappingLogic: options.conditional ? 'false' : 'true',
        },
      ],
    }),
    isPaused: Boolean(options.paused),
    updateBranches: [{ id: readyId, name: 'tnyx-preview' }],
  };
  const destinationRows = () => {
    if (options.missingRows || (!writes && !options.existing)) return [];
    const rows = ota.map((item, i) => ({
      ...item,
      branch: {
        id: destination === 'tnyx-preview' ? readyId : draftId,
        name: destination,
      },
      runtime: { version: item.runtimeVersion },
      isGitWorkingTreeDirty: !!options.dirty,
      actor: { id: 'actor' },
      ...(options.otherGroup ? { group: mainGroup } : {}),
      ...(options.wrongBranchMessage
        ? { message: 'contradicts selected PR' }
        : {}),
      ...(!writes
        ? {
            id:
              options.reuseId && !i
                ? item.id
                : '55555555-2222-4333-8444-55555555555' + i,
            group: options.reuseGroup
              ? item.group
              : '55555555-2222-4333-8444-555555555559',
            message: 'older PR source',
          }
        : {}),
    }));
    if (options.splitRow)
      rows.push({ ...rows[0], id: '55555555-2222-4333-8444-555555555558' });
    if (options.splitGroup) rows.push({ ...rows[0], group: mainGroup });
    return rows;
  };
  const branches = () => [
    ...(options.siblingDrift
      ? [
          {
            name: 'pr-draft-99',
            id: writes ? mainGroup : otaGroup,
            updates: [],
          },
        ]
      : []),
    ...(options.manyBranches
      ? Array.from({ length: 50 }, (_, i) => ({
          name: `pr-draft-${i + 100}`,
          id: `44444444-4444-4444-8444-${String(i).padStart(12, '0')}`,
          updates: [],
        }))
      : []),
    ...(options.noMain
      ? []
      : [
          {
            name: 'expo-go-preview',
            id: mainId,
            updates: options.badMain ? [] : selectedRows,
          },
        ]),
    {
      name: 'tnyx-preview',
      id: options.changedReady && writes ? draftId : readyId,
      updates: destination === 'tnyx-preview' ? destinationRows() : [],
    },
    ...(destination === 'pr-draft-7' && writes
      ? [{ name: destination, id: draftId, updates: destinationRows() }]
      : []),
    ...(options.duplicate
      ? [{ name: 'tnyx-preview', id: draftId, updates: [] }]
      : []),
  ];
  const channels = () =>
    options.lostChannel && writes
      ? []
      : [
          channel,
          ...(options.mappedMain
            ? [
                {
                  name: 'production',
                  branchMapping: JSON.stringify({
                    version: 0,
                    data: [{ branchId: mainId }],
                  }),
                  updateBranches: [{ id: mainId, name: 'expo-go-preview' }],
                },
              ]
            : []),
          ...(options.mappedDraft && writes
            ? [
                {
                  name: 'draft-channel',
                  branchMapping: JSON.stringify({
                    version: 0,
                    data: [{ branchId: draftId }],
                  }),
                  updateBranches: [{ id: draftId, name: destination }],
                },
              ]
            : []),
          ...(options.invalidReady ? [{ ...channel }] : []),
          ...(options.badSibling
            ? [
                {
                  name: 'pr-draft-99',
                  branchMapping: '{"version":0,"data":[]}',
                  updateBranches: [],
                },
              ]
            : []),
        ];
  const message = `TNYX ${operation === 'publish_update' ? 'Ready' : 'Draft'} PR #7 ${prHead}`;
  const ota = ['android', 'ios'].map((platform, i) => ({
    id: `33333333-3333-4333-8333-00000000000${i}`,
    group: otaGroup,
    branch: destination,
    platform,
    runtimeVersion: 'exposdk:58.0.0',
    gitCommitHash: mainHead,
    message,
  }));
  if (options.single) ota.pop();
  if (options.duplicateId) ota[1].id = ota[0].id;
  const deps = {
    currentMain: () =>
      options.staleMain && writes ? 'c'.repeat(40) : mainHead,
    admit: () => {
      if (options.stalePr && writes) throw Error('Stale PR');
      return { head: prHead, base: mainHead };
    },
    verifyBundle: () => {
      if (options.badArtifact) throw Error('Invalid artifact');
      return { runtimeVersion: 'exposdk:58.0.0' };
    },
    authenticate: async (project) => {
      assert.deepEqual(project, primary);
      if (options.envMismatch) throw Error('Conflicting preview environment.');
      authenticated.push(project.EAS_PROJECT_ID);
    },
    authenticateCard: async (project) => {
      assert.equal(mode, 'dedicated');
      assert.deepEqual(project, card);
      authenticated.push(project.EAS_PROJECT_ID);
    },
    fileExists: () => true,
    token: 'synthetic',
    readPages: (_bin, cmd, limit, extract) => {
      const inventory = cmd === 'branch:list' ? branches() : channels();
      if (!options.manyBranches) return inventory;
      return readEasPages(
        'eas',
        cmd,
        limit,
        extract,
        {},
        '/fixture',
        (_b, args) => {
          const offset = Number(args[args.indexOf('--offset') + 1]);
          const slice = inventory.slice(offset, offset + limit);
          return JSON.stringify(
            cmd === 'branch:list' ? slice : { currentPage: slice },
          );
        },
      );
    },
    spawn: (_bin, args, settings) => {
      assert.equal(settings.env.EAS_PROJECT_ID, primary.EAS_PROJECT_ID);
      assert.equal(args[args.indexOf('--branch') + 1], destination);
      assert.equal(
        args[args.indexOf('--platform') + 1],
        options.single ? 'android' : 'all',
      );
      writes++;
      return options.ambiguous
        ? { status: 1 }
        : {
            status: 0,
            stdout: JSON.stringify(
              options.wrongMutationMessage
                ? ota.map((u) => ({ ...u, message: 'different source' }))
                : ota,
            ),
          };
    },
    execute: (_bin, args) => {
      if (args[0] === 'merge-base') {
        ancestryChecks++;
        if (options.badAncestry) throw Error('Unrecognized ancestry');
        return '';
      }
      if (options.rawGroupFailure && args[0] === 'update:view')
        throw Error('SYNTHETIC_PRIVATE_MARKER');
      if (args[0] === 'update:view')
        return JSON.stringify(
          args[1] === mainGroup ? selectedView : options.badView ? [] : ota,
        );
      throw Error('Unexpected command');
    },
    emit: () => {
      summaries++;
    },
  };
  try {
    const receipt = await publishOtaCommand(
      [
        operation,
        '/fixture',
        '7',
        prHead,
        mainHead,
        options.single ? 'android' : 'all',
      ],
      {
        ...primary,
        EXPO_MAIN_CARD_MODE: mode,
        EXPO_CARD_SLUG: card?.EXPO_SLUG ?? '',
        EAS_CARD_PROJECT_ID: card?.EAS_PROJECT_ID ?? '',
      },
      deps,
    );
    return { receipt, writes, summaries, authenticated, ancestryChecks };
  } catch (error) {
    return { error, writes, summaries, authenticated };
  }
}

for (const [operation, label] of [
  ['publish_draft_update', 'Draft'],
  ['publish_update', 'Ready'],
]) {
  test(`actual Shared ${label} OTA runtime verifies publication and readback`, async () => {
    const r = await run(operation, 'shared');
    assert.ifError(r.error);
    assert.equal(r.writes, 1);
    assert.equal(r.summaries, 1);
    assert.equal(r.receipt.head, prHead);
    assert.equal(r.receipt.publisherHead, mainHead);
  });
  for (const mode of ['dedicated', 'disabled']) {
    test(`actual ${mode} ${label} OTA runtime preserves primary identity`, async () => {
      const r = await run(operation, mode);
      assert.ifError(r.error);
      assert.equal(r.writes, 1);
      assert.equal(
        r.authenticated.filter((id) => id !== primary.EAS_PROJECT_ID).length,
        mode === 'dedicated' ? 1 : 0,
      );
    });
  }
}

test('Ready replacement accepts fresh IDs with separate old history and supports one platform', async () => {
  for (const single of [false, true]) {
    const r = await run('publish_update', 'shared', { existing: true, single });
    assert.ifError(r.error);
    assert.equal(r.summaries, 1);
    assert.equal(r.receipt.updates.length, single ? 1 : 2);
  }
});

test('OTA authenticated reads suppress child and JSON details before mutation', async () => {
  for (const read of [
    () => {
      throw Error('SYNTHETIC_PRIVATE_MARKER');
    },
    () => 'SYNTHETIC_PRIVATE_MARKER',
  ]) {
    assert.throws(
      () =>
        readEasPages('eas', 'branch:list', 50, (v) => v, {}, '/fixture', read),
      (error) =>
        /branch:list/.test(error.message) &&
        !error.message.includes('SYNTHETIC_PRIVATE_MARKER'),
    );
  }
  const r = await run('publish_draft_update', 'shared', {
    rawGroupFailure: true,
  });
  assert.match(r.error.message, /update:view/);
  assert.doesNotMatch(r.error.message, /SYNTHETIC_PRIVATE_MARKER/);
  assert.equal(r.writes, 0);
  assert.equal(r.summaries, 0);
});

test('first Shared Draft works without a Main branch', async () => {
  const r = await run('publish_draft_update', 'shared', { noMain: true });
  assert.ifError(r.error);
  assert.equal(r.writes, 1);
});

test('Shared-to-Dedicated migration preserves an ancestry-verified historical Main', async () => {
  const r = await run('publish_update', 'dedicated', { historical: true });
  assert.ifError(r.error);
  assert.equal(r.writes, 1);
  assert.equal(r.ancestryChecks, 2);
});

test('bounded inventory reads Main beyond the first page', () => {
  const first = Array.from({ length: 50 }, (_, i) => ({
    name: `pr-draft-${i + 1}`,
  }));
  const main = { name: 'expo-go-preview' };
  const calls = [];
  const rows = readEasPages(
    'eas',
    'branch:list',
    50,
    (value) => value,
    {},
    '/fixture',
    (_bin, args) => {
      const offset = Number(args[args.indexOf('--offset') + 1]);
      calls.push(offset);
      return JSON.stringify(offset === 0 ? first : [main]);
    },
  );
  assert.deepEqual(calls, [0, 50]);
  assert.deepEqual(rows[50], main);
});

test('actual Shared OTA runtime verifies Main beyond the first inventory page', async () => {
  const r = await run('publish_draft_update', 'shared', { manyBranches: true });
  assert.ifError(r.error);
  assert.equal(r.writes, 1);
});

test('unsafe Main and ambiguous publication fail without success receipt', async () => {
  for (const options of [
    { badMain: true },
    { mappedMain: true },
    { ambiguous: true },
    { badView: true },
  ]) {
    const r = await run('publish_draft_update', 'shared', options);
    assert(r.error);
    assert.equal(r.summaries, 0);
    assert(r.writes <= 1);
  }
});

for (const [name, operation, options] of [
  [
    'previous group reused',
    'publish_update',
    { existing: true, reuseGroup: true },
  ],
  [
    'previous update reused',
    'publish_update',
    { existing: true, reuseId: true },
  ],
  ['duplicate platform in current group', 'publish_update', { splitRow: true }],
  [
    'selected update ID in another group',
    'publish_draft_update',
    { splitGroup: true },
  ],
  [
    'contradictory mutation message',
    'publish_update',
    { wrongMutationMessage: true },
  ],
  [
    'contradictory branch message',
    'publish_draft_update',
    { wrongBranchMessage: true },
  ],
  [
    'Ready channel lost during Draft',
    'publish_draft_update',
    { lostChannel: true },
  ],
  [
    'conflicting server preview environment',
    'publish_update',
    { envMismatch: true },
  ],
  ['conflicting Main channel', 'publish_draft_update', { mappedMain: true }],
  ['Draft mapped to channel', 'publish_draft_update', { mappedDraft: true }],
  ['invalid Ready mapping', 'publish_update', { invalidReady: true }],
  ['ambiguous branch identity', 'publish_update', { duplicate: true }],
  ['unknown Main provenance', 'publish_update', { badMain: true }],
  [
    'unrecognized Main ancestry',
    'publish_update',
    { historical: true, badAncestry: true },
  ],
  ['changed branch identity', 'publish_update', { changedReady: true }],
  ['conditional Ready targeting', 'publish_update', { conditional: true }],
  ['paused Ready channel', 'publish_update', { paused: true }],
  [
    'conflicting Ready channel during Draft',
    'publish_draft_update',
    { conditional: true },
  ],
  ['other Draft channel collision', 'publish_update', { badSibling: true }],
  ['sibling branch substitution', 'publish_update', { siblingDrift: true }],
  ['duplicated update IDs', 'publish_update', { duplicateId: true }],
  [
    'missing branch update evidence',
    'publish_draft_update',
    { missingRows: true },
  ],
  [
    'branch and service group disagreement',
    'publish_update',
    { otherGroup: true },
  ],
  ['dirty publisher metadata', 'publish_draft_update', { dirty: true }],
  ['stale publisher main', 'publish_update', { staleMain: true }],
  ['stale PR', 'publish_update', { stalePr: true }],
  ['invalid artifact', 'publish_update', { badArtifact: true }],
  ['mismatched group readback', 'publish_update', { badView: true }],
  [
    'ambiguous publication outcome without retry',
    'publish_update',
    { ambiguous: true },
  ],
]) {
  test(`actual OTA runtime rejects ${name}`, async () => {
    const result = await run(operation, 'shared', options);
    assert(result.error);
    assert.equal(result.summaries, 0);
    assert(result.writes <= 1);
  });
}
