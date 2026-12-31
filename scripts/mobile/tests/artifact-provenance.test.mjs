import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import {
  chmodSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  symlinkSync,
  truncateSync,
  writeFileSync,
} from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import {
  captureArtifact,
  expectedSdkVersion,
  hash,
  isolatedDockerArgs,
  requireArtifactApiIdentity,
  runIsolatedExport,
  trustedAdmission,
  verifyCapturedArtifact,
} from '../artifact-provenance.mjs';
import { root } from '../common.mjs';

const project = {
  EXPO_OWNER: 'synthetic-owner',
  EXPO_SLUG: 'synthetic-app',
  EAS_PROJECT_ID: '11111111-2222-4333-8444-555555555555',
};
const git = (cwd, ...args) =>
  String(execFileSync('git', args, { cwd, encoding: 'utf8' })).trim();

function fixture() {
  const temp = mkdtempSync(join(tmpdir(), 'tnyx-provenance-'));
  const source = join(temp, 'source');
  const stage = join(temp, 'stage');
  mkdirSync(source);
  git(source, 'init', '-q');
  writeFileSync(join(source, 'pnpm-lock.yaml'), 'lockfileVersion: 9.0\n');
  mkdirSync(join(source, 'apps/mobile'), { recursive: true });
  writeFileSync(
    join(source, 'apps/mobile/package.json'),
    readFileSync(join(root, 'apps/mobile/package.json')),
  );
  git(source, 'add', 'pnpm-lock.yaml', 'apps/mobile/package.json');
  git(
    source,
    '-c',
    'user.name=Synthetic',
    '-c',
    'user.email=synthetic@example.invalid',
    '-c',
    'commit.gpgsign=false',
    'commit',
    '-qm',
    'synthetic source',
  );
  const head = git(source, 'rev-parse', 'HEAD');
  const env = {
    GITHUB_REPOSITORY_ID: '1496080772',
    GITHUB_REPOSITORY: 'im-tnyx/Tnyx',
    GITHUB_RUN_ID: '12345',
    GITHUB_RUN_ATTEMPT: '1',
    GITHUB_SHA: 'b'.repeat(40),
    PR_NUMBER: '12',
    HEAD_SHA: head,
    BASE_SHA: 'a'.repeat(40),
    OPERATION: 'publish_update',
    PLATFORM: 'android',
  };
  const admission = trustedAdmission(env, project);
  const config = {
    owner: project.EXPO_OWNER,
    slug: project.EXPO_SLUG,
    extra: { eas: { projectId: project.EAS_PROJECT_ID } },
    android: { package: 'dev.tnyx.preview' },
    ios: { bundleIdentifier: 'dev.tnyx.preview' },
    updates: { url: `https://u.expo.dev/${project.EAS_PROJECT_ID}` },
    runtimeVersion: { policy: 'sdkVersion' },
    sdkVersion: '58.0.0',
  };
  const exportFiles = () => {
    mkdirSync(join(stage, 'ota-export', 'bundles'), { recursive: true });
    writeFileSync(join(stage, 'config.json'), JSON.stringify(config));
    writeFileSync(join(stage, 'ota-export', 'bundles', 'android.js'), 'bundle');
    writeFileSync(
      join(stage, 'ota-export', 'metadata.json'),
      JSON.stringify({
        bundler: 'metro',
        fileMetadata: { android: { bundle: 'bundles/android.js', assets: [] } },
      }),
    );
  };
  return { temp, source, stage, env, admission, config, exportFiles, head };
}

test('trusted admission binds repository, PR, revision, run and Expo identity', () => {
  const f = fixture();
  try {
    assert.equal(f.admission.head, f.head);
    assert.equal(f.admission.prState, 'ready');
    assert.equal(expectedSdkVersion(f.source), '58.0.0');
    for (const key of [
      'GITHUB_REPOSITORY_ID',
      'GITHUB_REPOSITORY',
      'GITHUB_RUN_ID',
      'GITHUB_RUN_ATTEMPT',
      'GITHUB_SHA',
      'PR_NUMBER',
      'HEAD_SHA',
      'BASE_SHA',
      'OPERATION',
      'PLATFORM',
    ]) {
      assert.throws(() =>
        trustedAdmission({ ...f.env, [key]: 'wrong' }, project),
      );
    }
    assert.equal(
      trustedAdmission({ ...f.env, OPERATION: 'publish_draft_update' }, project)
        .prState,
      'draft',
    );
  } finally {
    rmSync(f.temp, { recursive: true, force: true });
  }
});

test('trusted SDK contract rejects a changed PR dependency declaration', () => {
  const f = fixture();
  try {
    writeFileSync(
      join(f.source, 'apps/mobile/package.json'),
      '{"dependencies":{"expo":"59.0.0"}}',
    );
    assert.throws(() => expectedSdkVersion(f.source), /dependency contract/);
  } finally {
    rmSync(f.temp, { recursive: true, force: true });
  }
});

test('one-off container receives no token, runner command file, socket or trusted script mount', () => {
  const f = fixture();
  try {
    const args = isolatedDockerArgs(f.source, f.stage, f.admission, project);
    const joined = args.join(' ');
    for (const forbidden of [
      'GH_TOKEN',
      'EXPO_TOKEN',
      'GITHUB_OUTPUT',
      'GITHUB_ENV',
      'GITHUB_PATH',
      'docker.sock',
      '/trusted/scripts',
    ])
      assert(!joined.includes(forbidden), forbidden);
    assert.match(joined, /dst=\/input,readonly/);
    assert.match(joined, /type=volume,dst=\/home\/node/);
    assert.doesNotMatch(joined, /type=bind,src=[^ ]+,dst=\/output/);
    assert.equal(args.filter((x) => x.startsWith('type=bind,')).length, 1);
    assert.match(joined, /--read-only/);
    assert.match(joined, /--cap-drop=ALL/);
    assert.match(joined, /--security-opt=no-new-privileges/);
    assert.match(joined, /--user 1000:1000/);
    assert.match(joined, /node:24\.22\.3-bookworm@sha256:[0-9a-f]{64}/);
  } finally {
    rmSync(f.temp, { recursive: true, force: true });
  }
});

test('failed container execution is removed and cannot reach trusted capture', () => {
  const f = fixture();
  try {
    const calls = [];
    assert.throws(
      () =>
        runIsolatedExport(
          f.source,
          f.stage,
          f.admission,
          project,
          (_bin, args, options) => {
            calls.push(args[0]);
            assert.deepEqual(options.stdio, ['ignore', 'pipe', 'pipe']);
            if (args[0] === 'start')
              return { status: 1, stdout: '::set-output name=head::forged' };
            return { status: 0, stdout: '' };
          },
        ),
      /Docker step failed: start/,
    );
    assert.deepEqual(calls, ['create', 'start', 'rm']);
  } finally {
    rmSync(f.temp, { recursive: true, force: true });
  }
});

test('host capture binds source and files after isolated process exit', () => {
  const f = fixture();
  try {
    runIsolatedExport(f.source, f.stage, f.admission, project, (_bin, args) => {
      if (args[0] === 'cp') f.exportFiles();
      return { status: 0, stdout: args[0] === 'inspect' ? 'exited 0\n' : '' };
    });
    const receiptSha = captureArtifact(f.source, f.stage, f.admission, project);
    const tree = git(f.source, 'rev-parse', `${f.head}^{tree}`);
    const lock = hash(readFileSync(join(f.source, 'pnpm-lock.yaml')));
    assert.equal(
      verifyCapturedArtifact(
        f.stage,
        receiptSha,
        f.admission,
        project,
        tree,
        lock,
      ).head,
      f.head,
    );
    assert.throws(() =>
      verifyCapturedArtifact(
        f.stage,
        receiptSha,
        { ...f.admission, prNumber: '13' },
        project,
        tree,
        lock,
      ),
    );
    assert.throws(() =>
      verifyCapturedArtifact(
        f.stage,
        receiptSha,
        { ...f.admission, base: 'c'.repeat(40) },
        project,
        tree,
        lock,
      ),
    );
    assert.throws(() =>
      verifyCapturedArtifact(
        f.stage,
        receiptSha,
        { ...f.admission, runId: '999' },
        project,
        tree,
        lock,
      ),
    );
    assert.throws(() =>
      verifyCapturedArtifact(
        f.stage,
        receiptSha,
        f.admission,
        project,
        'c'.repeat(40),
        lock,
      ),
    );
    assert.throws(() =>
      verifyCapturedArtifact(
        f.stage,
        receiptSha,
        f.admission,
        project,
        tree,
        'c'.repeat(64),
      ),
    );
    assert.throws(() =>
      verifyCapturedArtifact(
        f.stage,
        '0'.repeat(64),
        f.admission,
        project,
        tree,
        lock,
      ),
    );
    writeFileSync(
      join(f.stage, 'ota-export', 'bundles', 'android.js'),
      'tampered',
    );
    assert.throws(() =>
      verifyCapturedArtifact(
        f.stage,
        receiptSha,
        f.admission,
        project,
        tree,
        lock,
      ),
    );
  } finally {
    rmSync(f.temp, { recursive: true, force: true });
  }
});

test('capture rejects forged metadata, unsafe files, executable files and oversize output', () => {
  for (const mutate of [
    (f) => writeFileSync(join(f.stage, 'ota-export', 'source.json'), '{}'),
    (f) => symlinkSync('/etc/passwd', join(f.stage, 'ota-export', 'escape')),
    (f) => {
      rmSync(join(f.stage, 'config.json'));
      symlinkSync('/etc/passwd', join(f.stage, 'config.json'));
    },
    (f) => {
      f.config.owner = 'wrong-owner';
      writeFileSync(join(f.stage, 'config.json'), JSON.stringify(f.config));
    },
    (f) => {
      f.config.sdkVersion = '59.0.0';
      writeFileSync(join(f.stage, 'config.json'), JSON.stringify(f.config));
    },
    (f) =>
      chmodSync(join(f.stage, 'ota-export', 'bundles', 'android.js'), 0o755),
    (f) =>
      truncateSync(
        join(f.stage, 'ota-export', 'bundles', 'android.js'),
        536_870_913,
      ),
    (f) =>
      writeFileSync(join(f.stage, 'ota-export', 'unexpected.sh'), 'exit 0'),
    (f) => writeFileSync(join(f.stage, 'ota-export', '.hidden'), 'hidden'),
    (f) =>
      writeFileSync(
        join(f.stage, 'ota-export', 'metadata.json'),
        ' '.repeat(1_000_001),
      ),
    (f) =>
      writeFileSync(
        join(f.stage, 'ota-export', 'metadata.json'),
        JSON.stringify({
          bundler: 'metro',
          fileMetadata: { android: { bundle: '../escape.js', assets: [] } },
        }),
      ),
  ]) {
    const f = fixture();
    try {
      mkdirSync(f.stage);
      f.exportFiles();
      mutate(f);
      assert.throws(() =>
        captureArtifact(f.source, f.stage, f.admission, project),
      );
    } finally {
      rmSync(f.temp, { recursive: true, force: true });
    }
  }
});

test('GitHub artifact identity rejects substitution, replay and digest mismatch', () => {
  const f = fixture();
  try {
    const digest = 'c'.repeat(64);
    const artifact = {
      id: 333,
      name: 'tnyx-ota-12345-1',
      expired: false,
      digest: `sha256:${digest}`,
      workflow_run: {
        id: 12345,
        repository_id: 1496080772,
        head_repository_id: 1496080772,
        head_sha: f.admission.trustedWorkflowRevision,
      },
    };
    assert.doesNotThrow(() =>
      requireArtifactApiIdentity(artifact, f.admission, '333', digest),
    );
    for (const changed of [
      { id: 334 },
      { name: 'tnyx-ota-999-1' },
      { expired: true },
      { digest: `sha256:${'d'.repeat(64)}` },
      { workflow_run: { ...artifact.workflow_run, id: 999 } },
      { workflow_run: { ...artifact.workflow_run, repository_id: 999 } },
      { workflow_run: { ...artifact.workflow_run, head_sha: 'd'.repeat(40) } },
    ])
      assert.throws(() =>
        requireArtifactApiIdentity(
          { ...artifact, ...changed },
          f.admission,
          '333',
          digest,
        ),
      );
  } finally {
    rmSync(f.temp, { recursive: true, force: true });
  }
});
