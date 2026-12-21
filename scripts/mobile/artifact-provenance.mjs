import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import {
  appendFileSync,
  existsSync,
  lstatSync,
  mkdirSync,
  readFileSync,
  readdirSync,
  rmSync,
  statSync,
  writeFileSync,
} from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  capture as commandOutput,
  requireCurrentMain,
  root,
} from './common.mjs';
import {
  otaBranch,
  recordArtifactIntegrity,
  requireOtaBundle,
  selectOtaPreview,
  verifySourceTree,
} from './draft-preview.mjs';
import { requireRuntimeProject } from './expo-identity.mjs';
import { requirePreviewConfig } from './expo-identity.mjs';
import { verifyOtaBundle } from './main-card.mjs';

const sha = /^[0-9a-f]{40}$/;
const sha256 = /^[0-9a-f]{64}$/;
const positive = /^[1-9][0-9]*$/;
const image =
  'node:24.22.3-bookworm@sha256:49f7adaf9f1574bc45c20ea317139b39a59d7e758d0e93745e112fd85cb42623';
const maxBytes = 536_870_912;
const maxFiles = 10_000;

export function expectedSdkVersion(sourceRoot) {
  const trusted = readFileSync(join(root, 'apps/mobile/package.json'));
  if (
    sourceRoot &&
    !readFileSync(join(sourceRoot, 'apps/mobile/package.json')).equals(trusted)
  )
    throw new Error('PR Expo dependency contract differs from trusted main.');
  const expo = JSON.parse(trusted).dependencies?.expo;
  const match = /^([1-9][0-9]*)\.[0-9]+\.[0-9]+$/.exec(expo ?? '');
  if (!match) throw new Error('Trusted Expo SDK dependency is not exact.');
  return `${match[1]}.0.0`;
}

export function hash(bytes) {
  return createHash('sha256').update(bytes).digest('hex');
}

export function trustedAdmission(
  env = process.env,
  project = requireRuntimeProject(),
) {
  const admission = {
    version: 1,
    repositoryId: env.GITHUB_REPOSITORY_ID,
    repository: env.GITHUB_REPOSITORY,
    prNumber: env.PR_NUMBER,
    head: env.HEAD_SHA,
    base: env.BASE_SHA,
    prState: env.OPERATION === 'publish_update' ? 'ready' : 'draft',
    operation: env.OPERATION,
    platform: env.PLATFORM,
    runId: env.GITHUB_RUN_ID,
    runAttempt: env.GITHUB_RUN_ATTEMPT,
    trustedWorkflowRevision: env.GITHUB_SHA,
    project: {
      owner: project.EXPO_OWNER,
      slug: project.EXPO_SLUG,
      id: project.EAS_PROJECT_ID,
    },
  };
  if (
    admission.repositoryId !== '1496080772' ||
    admission.repository !== 'im-tnyx/Tnyx' ||
    !positive.test(admission.prNumber ?? '') ||
    !sha.test(admission.head ?? '') ||
    !sha.test(admission.base ?? '') ||
    !sha.test(admission.trustedWorkflowRevision ?? '') ||
    !positive.test(admission.runId ?? '') ||
    admission.runAttempt !== '1' ||
    !['publish_update', 'publish_draft_update'].includes(admission.operation) ||
    !['all', 'android', 'ios'].includes(admission.platform)
  ) {
    throw new Error('Invalid trusted OTA admission context.');
  }
  otaBranch(admission.operation, admission.prNumber);
  return admission;
}

function assertStage(stage, expectOutput) {
  if (!lstatSync(stage).isDirectory())
    throw new Error('OTA stage must be a real directory.');
  const names = readdirSync(stage).sort();
  if (
    names.join(',') !== (expectOutput ? 'config.json,ota-export' : '') ||
    (expectOutput && !lstatSync(join(stage, 'ota-export')).isDirectory())
  ) {
    throw new Error('OTA stage contains unexpected content.');
  }
}

export function isolatedDockerArgs(sourceRoot, stage, admission, project) {
  const mount = (src, dst, readonly = false) =>
    `type=bind,src=${resolve(src)},dst=${dst}${readonly ? ',readonly' : ''}`;
  return [
    'create',
    '--name',
    `tnyx-ota-${admission.runId}-${admission.runAttempt}`,
    '--init',
    '--pull=always',
    '--platform',
    'linux/amd64',
    '--read-only',
    '--cap-drop=ALL',
    '--security-opt=no-new-privileges',
    '--pids-limit=512',
    '--memory=6g',
    '--cpus=4',
    '--user',
    '1000:1000',
    '--tmpfs',
    '/work:rw,exec,mode=1777,size=4294967296',
    '--tmpfs',
    '/tmp:rw,exec,mode=1777,size=1073741824',
    '--mount',
    mount(sourceRoot, '/input', true),
    '--mount',
    'type=volume,dst=/home/node',
    '--env',
    `EXPO_OWNER=${project.EXPO_OWNER}`,
    '--env',
    `EXPO_SLUG=${project.EXPO_SLUG}`,
    '--env',
    `EAS_PROJECT_ID=${project.EAS_PROJECT_ID}`,
    '--env',
    'TNYX_APP_VARIANT=preview',
    '--env',
    'EXPO_NO_TELEMETRY=1',
    '--env',
    'EXPO_NO_DOTENV=1',
    '--env',
    'HOME=/home/node',
    '--env',
    `OTA_PLATFORM=${admission.platform}`,
    '--env',
    'COREPACK_ENABLE_DOWNLOAD_PROMPT=0',
    image,
    '/bin/bash',
    '-euc',
    'mkdir -p /work/src /home/node/output/ota-export; cp -a /input/. /work/src/; cd /work/src; corepack pnpm install --frozen-lockfile --ignore-scripts; cd apps/mobile; node node_modules/expo/bin/cli config --type public --json > /home/node/output/config.json; if [ "$OTA_PLATFORM" = all ]; then set -- --platform android --platform ios; else set -- --platform "$OTA_PLATFORM"; fi; node node_modules/expo/bin/cli export "$@" --output-dir /home/node/output/ota-export; node node_modules/eslint/bin/eslint.js . --max-warnings 0; node node_modules/typescript/bin/tsc --noEmit; node --test tests/*.test.cjs',
  ];
}

export function runIsolatedExport(
  sourceRoot,
  stage,
  admission,
  project,
  run = spawnSync,
) {
  if (existsSync(stage)) assertStage(stage, false);
  else mkdirSync(stage, { recursive: true });
  verifySourceTree(sourceRoot, admission.head);
  const name = `tnyx-ota-${admission.runId}-${admission.runAttempt}`;
  let created = false;
  const docker = (args, timeout = 1_800_000) => {
    // Never forward PR logs into the Actions command parser.
    const result = run('docker', args, {
      cwd: root,
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'pipe'],
      maxBuffer: 8 * 1024 * 1024,
      timeout,
    });
    if (result.error || result.status !== 0)
      throw new Error(`Isolated PR export Docker step failed: ${args[0]}.`);
    return String(result.stdout ?? '').trim();
  };
  try {
    docker(isolatedDockerArgs(sourceRoot, stage, admission, project), 180_000);
    created = true;
    docker(['start', '-a', name]);
    if (
      docker(
        ['inspect', '--format', '{{.State.Status}} {{.State.ExitCode}}', name],
        30_000,
      ) !== 'exited 0'
    )
      throw new Error('Isolated PR container did not exit successfully.');
    docker(['cp', `${name}:/home/node/output/.`, stage], 180_000);
  } finally {
    // A timed-out Docker client must not leave a writer alive during capture.
    if (created) docker(['rm', '-fv', name], 30_000);
  }
  verifySourceTree(sourceRoot, admission.head);
  assertStage(stage, true);
}

function scanFiles(dir) {
  let bytes = 0;
  const files = [];
  const visit = (relative, depth) => {
    if (depth > 32 || relative.length > 1024)
      throw new Error('OTA artifact path exceeds bounds.');
    const entry = join(dir, relative);
    const info = lstatSync(entry);
    if (info.isSymbolicLink())
      throw new Error('OTA artifact contains a symlink.');
    if (info.isDirectory()) {
      const names = readdirSync(entry);
      if (new Set(names.map((n) => n.toLowerCase())).size !== names.length)
        throw new Error('OTA artifact paths collide by case.');
      for (const name of names) {
        if (!name || name.startsWith('.') || /[\\\x00-\x1f\x7f]/.test(name))
          throw new Error('Unsafe OTA artifact path.');
        visit(relative ? `${relative}/${name}` : name, depth + 1);
      }
    } else if (info.isFile()) {
      bytes += info.size;
      if (bytes > maxBytes || files.length + 1 > maxFiles)
        throw new Error('OTA artifact exceeds size or file-count limit.');
      if ((info.mode & 0o111) !== 0)
        throw new Error('Executable OTA artifact file rejected.');
      files.push({
        path: relative,
        sha256: hash(readFileSync(entry)),
      });
    } else {
      throw new Error('OTA artifact contains a nonregular file.');
    }
  };
  visit('', 0);
  return files.sort((a, b) => a.path.localeCompare(b.path, 'en'));
}

export function captureArtifact(sourceRoot, stage, admission, project) {
  assertStage(stage, true);
  verifySourceTree(sourceRoot, admission.head);
  const dir = join(stage, 'ota-export');
  // Config and bundle bytes came from untrusted PR execution. Validate them,
  // then create identity claims and hashes on the trusted host after exit.
  if (
    !lstatSync(join(stage, 'config.json')).isFile() ||
    statSync(join(stage, 'config.json')).size > 1_000_000 ||
    existsSync(join(dir, 'source.json')) ||
    existsSync(join(dir, 'integrity.json'))
  )
    throw new Error('Untrusted export supplied security metadata.');
  const config = JSON.parse(readFileSync(join(stage, 'config.json'), 'utf8'));
  requirePreviewConfig(config, project);
  scanFiles(dir);
  if (
    !lstatSync(join(dir, 'metadata.json')).isFile() ||
    statSync(join(dir, 'metadata.json')).size > 1_000_000
  )
    throw new Error('Untrusted Expo export metadata exceeds bounds.');
  verifyOtaBundle(dir, admission.platform);
  const sdkVersion = config.sdkVersion;
  if (sdkVersion !== expectedSdkVersion(sourceRoot))
    throw new Error('Expo runtime differs from trusted SDK contract.');
  writeFileSync(
    join(dir, 'source.json'),
    JSON.stringify({
      prNumber: admission.prNumber,
      head: admission.head,
      base: admission.base,
      operation: admission.operation,
      branch: otaBranch(admission.operation, admission.prNumber),
      platform: admission.platform,
      sdkVersion,
      runtimeVersion: `exposdk:${sdkVersion}`,
      projectId: project.EAS_PROJECT_ID,
      owner: project.EXPO_OWNER,
      slug: project.EXPO_SLUG,
    }) + '\n',
    { flag: 'wx' },
  );
  recordArtifactIntegrity(dir);
  rmSync(join(stage, 'config.json'));
  const files = scanFiles(dir);
  const source = requireOtaBundle(
    dir,
    admission.prNumber,
    admission.head,
    admission.base,
    admission.operation,
    admission.platform,
    project,
  );
  const sourceTree = commandOutput(
    'git',
    ['rev-parse', `${admission.head}^{tree}`],
    { cwd: sourceRoot },
  );
  const lockDigest = hash(readFileSync(join(sourceRoot, 'pnpm-lock.yaml')));
  const receipt = {
    ...admission,
    sourceTree,
    lockDigest,
    declaredRuntime: source.runtimeVersion,
    files,
  };
  const bytes = Buffer.from(JSON.stringify(receipt) + '\n');
  writeFileSync(join(stage, 'receipt.json'), bytes, {
    flag: 'wx',
    mode: 0o600,
  });
  return hash(bytes);
}

export function verifyCapturedArtifact(
  stage,
  expectedSha,
  admission,
  project,
  sourceTree,
  lockDigest,
) {
  if (
    readdirSync(stage).sort().join(',') !== 'ota-export,receipt.json' ||
    !lstatSync(join(stage, 'receipt.json')).isFile() ||
    statSync(join(stage, 'receipt.json')).size > 1_000_000
  )
    throw new Error('Invalid trusted OTA capture package.');
  const bytes = readFileSync(join(stage, 'receipt.json'));
  if (!sha256.test(expectedSha ?? '') || hash(bytes) !== expectedSha)
    throw new Error('Trusted OTA receipt hash mismatch.');
  const receipt = JSON.parse(bytes.toString('utf8'));
  if (!sha.test(sourceTree ?? '') || !sha256.test(lockDigest ?? ''))
    throw new Error('Trusted source tree or lock identity missing.');
  if (receipt.declaredRuntime !== `exposdk:${expectedSdkVersion()}`)
    throw new Error('Captured OTA runtime differs from trusted SDK.');
  const source = requireOtaBundle(
    join(stage, 'ota-export'),
    admission.prNumber,
    admission.head,
    admission.base,
    admission.operation,
    admission.platform,
    project,
  );
  assert.deepEqual(
    receipt,
    {
      ...admission,
      sourceTree,
      lockDigest,
      declaredRuntime: source.runtimeVersion,
      files: scanFiles(join(stage, 'ota-export')),
    },
    'Trusted OTA receipt or artifact differs from admission.',
  );
  return receipt;
}

export function requireArtifactApiIdentity(artifact, admission, id, digest) {
  if (
    !positive.test(id ?? '') ||
    !sha256.test(digest ?? '') ||
    artifact?.id !== Number(id) ||
    artifact?.name !== `tnyx-ota-${admission.runId}-${admission.runAttempt}` ||
    artifact?.expired !== false ||
    artifact?.digest !== `sha256:${digest}` ||
    artifact?.workflow_run?.id !== Number(admission.runId) ||
    artifact?.workflow_run?.repository_id !== Number(admission.repositoryId) ||
    artifact?.workflow_run?.head_repository_id !==
      Number(admission.repositoryId) ||
    artifact?.workflow_run?.head_sha !== admission.trustedWorkflowRevision
  ) {
    throw new Error('GitHub artifact ID, digest or workflow origin mismatch.');
  }
}

function ghApi(endpoint) {
  return JSON.parse(
    commandOutput('gh', ['api', `repos/im-tnyx/Tnyx/${endpoint}`], {
      timeout: 30_000,
    }),
  );
}

if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  try {
    const [command, sourceRoot, stage] = process.argv.slice(2);
    const project = requireRuntimeProject();
    const admission = trustedAdmission(process.env, project);
    if (command === 'isolate') {
      runIsolatedExport(sourceRoot, stage, admission, project);
    } else if (command === 'capture') {
      requireCurrentMain();
      selectOtaPreview(
        admission.prNumber,
        admission.operation,
        ghApi,
        admission.head,
        admission.base,
        admission.trustedWorkflowRevision,
      );
      const digest = captureArtifact(sourceRoot, stage, admission, project);
      appendFileSync(process.env.GITHUB_OUTPUT, `receipt-sha=${digest}\n`);
    } else if (command === 'verify') {
      requireArtifactApiIdentity(
        ghApi(`actions/artifacts/${process.env.ARTIFACT_ID}`),
        admission,
        process.env.ARTIFACT_ID,
        process.env.ARTIFACT_DIGEST,
      );
      const sourceTree = ghApi(`git/commits/${admission.head}`).tree?.sha;
      const lockDigest = hash(readFileSync(join(root, 'pnpm-lock.yaml')));
      verifyCapturedArtifact(
        stage,
        process.env.RECEIPT_SHA,
        admission,
        project,
        sourceTree,
        lockDigest,
      );
    } else {
      throw new Error('Use isolate, capture or verify.');
    }
  } catch (error) {
    console.error(`OTA provenance: ${error.message}`);
    process.exitCode = 1;
  }
}
