const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');

const oldLoader = require.extensions['.ts'];
require.extensions['.ts'] = (module, filename) =>
  module._compile(
    ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        target: ts.ScriptTarget.ES2022,
      },
    }).outputText,
    filename,
  );
const {
  stepPosition,
} = require('../src/features/onboarding/onboardingPlan.ts');
const { buildFlow } = require('../src/features/onboarding/flowEngine.ts');
const {
  onboardingConfig,
} = require('../src/features/onboarding/onboardingConfig.ts');
const {
  startPreview,
  resumeStep,
  furthestVisited,
  setupValidation,
} = require('../src/features/onboarding/setupDraft.ts');
const {
  encodeCheckpoint,
  decodeCheckpoint,
} = require('../src/features/onboarding/preview/checkpoint.ts');
const {
  PreviewDraftStore,
} = require('../src/features/onboarding/preview/draftStore.ts');
if (oldLoader) require.extensions['.ts'] = oldLoader;
else delete require.extensions['.ts'];

const today = { day: 4, month: 7, year: 2026 };
const saved = (profile = 'New', step = 'currentWeight') => {
  const { draft, furthest } = startPreview(profile, step);
  return { profile, furthest, draft };
};
test.beforeEach(() => {
  globalThis.__DEV__ = true;
});
test.after(() => {
  delete globalThis.__DEV__;
});

test('every direct preview seeds just its prerequisites, with the same ordered progress and Back path', () => {
  for (const [profile, length, first] of [
    ['New', 10, 'username'],
    ['Mobile', 9, 'username'],
    ['Username', 9, 'fullName'],
    ['Both', 8, 'fullName'],
    ['Ready', 5, 'units'],
  ]) {
    const flow = buildFlow('registered', profile);
    const { steps } = flow;
    assert.equal(steps.length, length);
    assert.equal(steps[0].id, first);
    assert.equal(stepPosition('password', flow, true).next, first);
    for (const [index, step] of steps.entries()) {
      const session = startPreview(profile, step.id);
      const { valid } = setupValidation(session.draft, '', today, true);
      for (const prior of steps.slice(0, index))
        assert.ok(valid[prior.id], prior.id);
      if (
        [
          'username',
          'fullName',
          'dateOfBirth',
          'sex',
          'activityLevel',
          'goal',
        ].includes(step.id)
      )
        assert.equal(valid[step.id], false);
      const pos = stepPosition(step.id, flow);
      assert.equal(pos.previous, steps[index - 1]?.id);
      assert.equal(pos.next, steps[index + 1]?.id ?? 'setupProgress');
      assert.equal(pos.progress, (100 * (index + 1)) / length);
      assert.equal(resumeStep(session, today).id, step.id);
    }
  }
  assert.throws(() => startPreview('Mobile', 'mobileNumber'));
  assert.throws(() => startPreview('Ready', 'sex'));
});

test('resume retains the highest visit, corrects earlier incomplete edits, and never uses defaults to advance', () => {
  const point = saved();
  const { steps } = buildFlow('registered', point.profile);
  assert.equal(
    furthestVisited(steps, point.furthest, 'fullName'),
    'currentWeight',
  );
  assert.equal(
    furthestVisited(steps, point.furthest, 'activityLevel'),
    'activityLevel',
  );
  point.draft.fullName = '  ';
  point.draft.username = 'a_';
  assert.equal(resumeStep(point, today).id, 'username');
  point.draft.username = 'sam_4';
  assert.equal(resumeStep(point, today).id, 'fullName');
  point.draft.fullName = 'Sam Lane';
  assert.equal(resumeStep(point, today).id, 'currentWeight');
  point.draft.birthDate = { year: 2025, month: 2, day: 29 };
  assert.equal(resumeStep(point, today).id, 'dateOfBirth');
  assert.equal(resumeStep(saved('Ready', 'units'), today).id, 'units');
  assert.equal(
    resumeStep(saved('New', 'mobileNumber'), today).id,
    'mobileNumber',
  );
});

test('device checkpoint round trip keeps mixed units and measurements and strips nested or injected editor fields', () => {
  const base = saved('Both', 'goal');
  base.draft.units = {
    system: 'Custom',
    custom: { height: 'ft/in', weight: 'kg', distance: 'miles' },
  };
  base.draft.heightMm = 1683;
  base.draft.weightKg = 75.198;
  base.draft.goal = 'Maintain';
  const input = structuredClone(base);
  input.start = 'email';
  input.email = 'demo@example.com';
  Object.assign(input.draft, {
    password: 'sample-only',
    code: '123456',
    mobileNumber: '1234567890',
  });
  input.draft.units.custom.token = 'test-token';
  input.draft.birthDate.mobile = 'test-number';
  const raw = encodeCheckpoint(input);
  assert.deepEqual(JSON.parse(raw), { version: 1, ...base });
  assert.deepEqual(decodeCheckpoint(raw, today), base);
  assert.equal(resumeStep(decodeCheckpoint(raw, today), today).id, 'goal');
});

test('restore rejects unrecognized, corrupt or out-of-bounds data and an invisible or auth checkpoint', () => {
  const good = saved('Ready', 'goal');
  for (const raw of [
    '[',
    'null',
    '[]',
    ' '.repeat(8200),
    JSON.stringify(good),
    JSON.stringify({ ...good, version: 2 }),
    JSON.stringify({ ...good, version: 1, profile: 'unknown' }),
    ...['sex', 'password', 'missing'].map((furthest) =>
      JSON.stringify({ ...good, version: 1, furthest }),
    ),
    ...[
      { heightMm: 2501 },
      { heightMm: 1700.1 },
      { weightKg: 29 },
      { fullName: 7 },
      { username: null },
      { birthDate: { day: 29, month: 2, year: 2025 } },
      { birthDate: { ...today, day: today.day + 1 } },
      { units: { system: 'Custom', custom: null } },
      { units: { system: 'Metric', custom: { height: 'm' } } },
      { sex: 'invalid' },
      { activityLevel: 'Unknown' },
      { goal: 'empty' },
    ].map((patch) =>
      JSON.stringify({
        ...good,
        version: 1,
        draft: { ...good.draft, ...patch },
      }),
    ),
  ]) {
    assert.equal(decodeCheckpoint(raw, today), null);
  }
});

function localStore(overrides = {}) {
  const ops = [];
  const storage = {
    getItem: async () => null,
    setItem: async (key, value) => ops.push([key, decodeCheckpoint(value)]),
    removeItem: async (key) => ops.push([key, null]),
    ...overrides,
  };
  const store = new PreviewDraftStore(storage);
  return { store, ops, status: () => store.getSnapshot().status };
}

const settle = () => new Promise((resolve) => setImmediate(resolve));

test('draft writes coalesce, background flush keeps edits and a cold read has no write side effect', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const { store, ops, status } = localStore();
  await store.load();
  assert.equal(status(), 'ready');
  assert.equal(ops.length, 0);
  const point = saved();
  store.save(point);
  await settle();
  store.save(point);
  for (const fullName of ['Sam', 'Sam Lane'])
    store.save({ ...point, draft: { ...point.draft, fullName } });
  t.mock.timers.tick(299);
  assert.equal(ops.length, 1);
  store.flush();
  await settle();
  assert.equal(ops.length, 2);
  assert.equal(ops[1][1].draft.fullName, 'Sam Lane');
  assert.ok(ops.every(([key]) => key === 'tnyx.preview.onboarding.v1'));
  const cold = localStore({ getItem: async () => encodeCheckpoint(ops[1][1]) });
  await cold.store.load();
  assert.equal(cold.ops.length, 0);
  assert.equal(
    resumeStep(cold.store.getSnapshot().point, today).id,
    'currentWeight',
  );
  cold.store.save(point);
  t.mock.timers.tick(300);
  await settle();
  assert.equal(cold.ops.length, 1);
});

test('completion clears after a slow in-flight save and drops superseded pending drafts', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const events = [];
  let finish;
  const { store, status } = localStore({
    setItem: () =>
      new Promise((resolve) => {
        events.push('write');
        finish = resolve;
      }),
    removeItem: async () => events.push('delete'),
  });
  await store.load();
  store.save(saved());
  store.save(saved('New', 'goal'));
  t.mock.timers.tick(3001);
  assert.equal(status(), 'slow');
  const removed = store.clearForHome();
  assert.deepEqual(events, ['write']);
  finish();
  assert.equal(await removed, true);
  await settle();
  assert.deepEqual(events, ['write', 'delete']);
  assert.equal(status(), 'ready');
  assert.equal(store.getSnapshot().point, null);
  t.mock.timers.tick(5000);
  assert.deepEqual(events, ['write', 'delete']);
});

test('failed, slow or damaged reads block silent overwrite and allow explicit recovery', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  let resolve;
  let attempts = 0;
  const { store, ops, status } = localStore({
    getItem: async () => {
      attempts++;
      if (attempts === 1) throw new Error('unavailable');
      if (attempts === 2)
        return new Promise((done) => {
          resolve = done;
        });
      return 'malformed';
    },
  });
  await store.load();
  assert.equal(status(), 'readError');
  store.save(saved());
  store.clear();
  store.retry();
  t.mock.timers.tick(3001);
  await settle();
  assert.equal(status(), 'readError');
  store.retry();
  await settle();
  resolve(encodeCheckpoint(saved()));
  await settle();
  assert.equal(status(), 'invalid');
  store.save(saved());
  assert.equal(ops.length, 0);
  store.clear();
  await settle();
  assert.equal(status(), 'ready');
  assert.deepEqual(ops, [['tnyx.preview.onboarding.v1', null]]);
});

test('write and deletion failures expose retry and retain the original intent', async () => {
  let writes = 0,
    clears = 0;
  const { store, status } = localStore({
    setItem: async () => {
      if (!writes++) throw new Error('full');
    },
    removeItem: async () => {
      if (!clears++) throw new Error('busy');
    },
  });
  await store.load();
  store.save(saved());
  await settle();
  assert.equal(status(), 'saveError');
  assert.deepEqual(store.getSnapshot().point, saved());
  store.retry();
  await settle();
  assert.equal(status(), 'ready');
  store.clear();
  await settle();
  assert.equal(status(), 'clearError');
  store.retry();
  await settle();
  assert.equal(status(), 'ready');
  assert.equal(store.getSnapshot().point, null);
  assert.deepEqual([writes, clears], [2, 2]);
});

test('release mode cannot read, save, or clear a preview checkpoint', async () => {
  globalThis.__DEV__ = false;
  const { store, ops, status } = localStore({
    getItem: async () => assert.fail('unexpected release read'),
  });
  await store.load();
  store.save(saved());
  store.flush();
  store.clear();
  assert.equal(status(), 'idle');
  assert.equal(ops.length, 0);
});
test('Setup progress follows Goal in the plan and never counts as a setup input or saved cursor', () => {
  for (const profile of ['New', 'Mobile', 'Username', 'Both', 'Ready']) {
    const flow = buildFlow('registered', profile);
    const { steps } = flow;
    const review = stepPosition('setupProgress', flow);
    assert.equal(review.previous, 'goal');
    assert.equal(review.next, undefined);
    assert.equal(review.progress, null);
    assert.equal(
      steps.some((s) => s.id === 'setupProgress'),
      false,
    );
    const sample = startPreview(profile, 'setupProgress');
    assert.equal(sample.furthest, 'goal');
    assert.equal(resumeStep(sample, today).id, 'goal');
    const { valid } = setupValidation(sample.draft, '', today, false);
    assert.ok(steps.every(({ id }) => valid[id]));
    assert.equal(
      decodeCheckpoint(
        JSON.stringify({ ...sample, version: 1, furthest: 'setupProgress' }),
      ),
      null,
    );
  }
});

test('Guest uses only its configured steps and has no account data, auth or review', () => {
  const flow = buildFlow('guest');
  assert.deepEqual(
    flow.steps.map((s) => s.id),
    ['units', 'goal'],
  );
  assert.equal(flow.showProfilePreview, false);
  assert.equal(flow.showCelebration, false);
  assert.equal(flow.allowSkip, true);
  const guest = startPreview('New', 'guest');
  assert.equal(guest.start, 'units');
  assert.equal(guest.draft.username, '');
  assert.equal(guest.draft.fullName, '');
  assert.equal(guest.draft.birthDate, null);
  assert.equal(guest.draft.sex, null);
  assert.equal(guest.draft.activityLevel, null);
  assert.equal(guest.draft.goal, null);
  assert.equal(stepPosition('units', flow, true).previous, undefined);
  assert.equal(stepPosition('units', flow).progress, 50);
  assert.equal(stepPosition('goal', flow).progress, 100);
  assert.equal(stepPosition('goal', flow).next, undefined);
  assert.throws(() => stepPosition('setupProgress', flow));
  assert.throws(() => stepPosition('loginEmail', flow));
  assert.throws(() => stepPosition('password', flow, true));
  assert.equal(
    setupValidation(guest.draft, '', today, false, flow.goalOptional).valid
      .goal,
    true,
  );
  assert.equal(
    setupValidation(guest.draft, '', today, false).valid.goal,
    false,
  );
});

test('known removed cursors keep the draft and restart at a visible question, never an auth field', () => {
  const previous = onboardingConfig.registered;
  const point = saved('New', 'goal');
  const raw = encodeCheckpoint(point);
  try {
    onboardingConfig.registered = {
      ...previous,
      steps: ['activityLevel', 'units', 'height'],
    };
    const restored = decodeCheckpoint(raw, today);
    assert.deepEqual(restored, point);
    assert.equal(resumeStep(restored, today).id, 'activityLevel');
    const result = startPreview('New', 'setupProgress');
    assert.equal(result.furthest, 'height');
    assert.equal(result.draft.goal, null);
    assert.equal(result.draft.fullName, '');
    assert.equal(result.draft.username, '');
    assert.equal(resumeStep(result, today).id, 'height');
    onboardingConfig.registered = {
      ...previous,
      steps: ['height', 'sex', 'units', 'activityLevel'],
    };
    assert.equal(resumeStep(restored, today).id, 'height');
    restored.furthest = 'activityLevel';
    assert.equal(resumeStep(restored, today).id, 'activityLevel');
    restored.draft.sex = null;
    assert.equal(resumeStep(restored, today).id, 'sex');
    onboardingConfig.registered = { ...previous, steps: [] };
    assert.equal(resumeStep(restored, today), undefined);
    assert.equal(buildFlow('registered').showCelebration, false);
    assert.equal(startPreview('New', 'email').furthest, undefined);
    assert.throws(() => startPreview('New', 'setupProgress'));
  } finally {
    onboardingConfig.registered = previous;
  }
});

test('configuration prevents duplicate, unknown and guest account steps', () => {
  const previous = onboardingConfig.guest;
  try {
    for (const steps of [
      ['units', 'units'],
      ['unknown'],
      ['mobileNumber'],
      ['username'],
      ['email'],
    ]) {
      onboardingConfig.guest = { ...previous, steps };
      assert.throws(() => buildFlow('guest'));
    }
  } finally {
    onboardingConfig.guest = previous;
  }
});
