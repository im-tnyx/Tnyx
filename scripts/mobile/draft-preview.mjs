import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { execFileSync, spawnSync } from 'node:child_process';
import {
  appendFileSync,
  existsSync,
  mkdirSync,
  readFileSync,
  readdirSync,
  lstatSync,
  writeFileSync,
} from 'node:fs';
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  capture,
  cleanEnvironment,
  repository,
  requireCurrentMain,
  root,
} from '../mobile/common.mjs';
import {
  verifyOtaBundle,
  inspectMainBranchInventory,
  inspectMainProvenance,
  latestBranchUpdates,
} from '../mobile/main-card.mjs';
import { validatePR } from '../codespaces/pull-latest-pr.mjs';
import {
  admittedDelivery as requireAdmittedDelivery,
  requireHostedProject,
  requireUpdateEnvironment,
  requirePreviewConfig,
  requireRuntimeProject,
  requireDeliveryContext,
} from './expo-identity.mjs';
import {
  readEasJson,
  readEasPages,
  requireNewUpdateGroup,
  requirePreviewChannels,
  requireStableBranches,
} from './publication-coordination.mjs';

const sha = /^[0-9a-f]{40}$/;
const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const draftSourcePath =
  /^(?:apps\/mobile\/(?:src|assets|tests)\/.+|docs\/.+\.md|\.ai\/.+\.md|README\.md)$/;
const readyBranch = 'tnyx-preview';

export function otaBranch(operation, number) {
  if (operation === 'publish_update') return readyBranch;
  if (operation === 'publish_draft_update') return draftBranch(number);
  throw new Error('Unsupported OTA operation.');
}

export function draftBranch(number) {
  if (!/^[1-9][0-9]*$/.test(String(number ?? ''))) {
    throw new Error('Positive PR number required for Draft OTA.');
  }
  return `pr-draft-${number}`;
}

export function selectOtaPreview(
  number,
  operation,
  api,
  expectedHead,
  expectedBase,
  currentMain,
) {
  if (!/^[1-9][0-9]*$/.test(String(number ?? ''))) {
    throw new Error('Positive PR number required.');
  }
  const pr = api(`pulls/${number}`);
  const head = validatePR(pr, number);
  if (!['publish_update', 'publish_draft_update'].includes(operation)) {
    throw new Error('Unsupported OTA operation.');
  }
  const draft = operation === 'publish_draft_update';
  if (pr.draft !== draft) {
    throw new Error(
      `${operation} requires an open ${draft ? 'Draft' : 'Ready'} PR.`,
    );
  }
  if (
    (expectedHead && head !== expectedHead) ||
    (expectedBase && pr.base.sha !== expectedBase) ||
    (currentMain && pr.base.sha !== currentMain)
  ) {
    throw new Error('Selected Draft PR moved.');
  }
  const compare = api(`compare/${pr.base.sha}...${head}?per_page=100`);
  const current = api(`pulls/${number}`);
  if (
    validatePR(current, number) !== head ||
    current.draft !== draft ||
    current.base.sha !== pr.base.sha
  ) {
    throw new Error('Selected Draft PR changed during admission.');
  }
  const files = Array.isArray(compare?.files) ? compare.files : null;
  if (
    !files ||
    !files.length ||
    compare.status !== 'ahead' ||
    compare.base_commit?.sha !== pr.base.sha ||
    compare.merge_base_commit?.sha !== pr.base.sha ||
    compare.behind_by !== 0 ||
    !Number.isSafeInteger(compare.ahead_by) ||
    compare.ahead_by < 1 ||
    (compare.total_commits ?? 0) > files.length * 50 + 50 ||
    files.length >= 100
  ) {
    throw new Error('Draft PR diff exceeds bounded source inspection.');
  }
  const allowedPath = (path) =>
    typeof path === 'string' && draftSourcePath.test(path);
  if (
    files.some(
      (file) =>
        !allowedPath(file?.filename) ||
        (file?.status === 'renamed' && !allowedPath(file.previous_filename)) ||
        (file?.previous_filename !== undefined &&
          !allowedPath(file.previous_filename)),
    )
  ) {
    throw new Error(
      'OTA requires a source/docs-only PR. Merge tooling, dependency, or workflow changes on main first.',
    );
  }
  return { head, base: pr.base.sha };
}

export function selectDraftPreview(number, api, expectedHead, expectedBase) {
  return selectOtaPreview(
    number,
    'publish_draft_update',
    api,
    expectedHead,
    expectedBase,
  );
}

export function assertUnmapped(channels, branch, branchId) {
  assert(Array.isArray(channels), 'Invalid EAS channels response.');
  for (const channel of channels) {
    assert(
      channel && typeof channel.name === 'string',
      'Invalid EAS channel entry.',
    );
    const mapping = JSON.parse(channel.branchMapping || '{}');
    assert.equal(mapping.version, 0, 'Unsupported EAS branch mapping version.');
    assert(Array.isArray(mapping.data), 'Invalid EAS channel mapping data.');
    if (
      mapping.data.some(
        (entry) =>
          !entry || typeof entry.branchId !== 'string' || !entry.branchId,
      ) ||
      !Array.isArray(channel.updateBranches) ||
      channel.updateBranches.some((entry) => !entry?.name || !entry?.id) ||
      channel.name === branch
    )
      throw Error('Invalid or conflicting Draft channel inventory.');
    const names = channel.updateBranches.map((b) => b.name);
    const ids = channel.updateBranches.map((b) => b.id);
    if (
      names.includes(branch) ||
      (branchId &&
        (ids.includes(branchId) ||
          mapping.data.some((entry) => entry?.branchId === branchId)))
    ) {
      throw new Error(
        `Channel ${channel.name} maps to isolated branch ${branch}.`,
      );
    }
  }
}

export function requireIsolation(eas, branch, phase, list = readEasPages) {
  if (!/^pr-draft-[1-9][0-9]*$/.test(branch)) {
    throw new Error('Unexpected Draft OTA branch namespace.');
  }
  if (!['before', 'after'].includes(phase)) {
    throw new Error('Unexpected Draft OTA isolation phase.');
  }
  try {
    const matches = list(eas, 'branch:list', 50, (v) => v).filter(
      (b) => b?.name === branch,
    );
    if (
      matches.some((b) => typeof b.id !== 'string' || !b.id) ||
      matches.length > 1 ||
      (phase === 'after' && matches.length !== 1)
    ) {
      throw new Error('Could not verify a unique Draft OTA branch.');
    }
    const channels = list(eas, 'channel:list', 25, (v) => v?.currentPage);
    assertUnmapped(channels, branch, matches[0]?.id);
    return matches[0]?.id ?? null;
  } catch (error) {
    if (phase === 'before') throw error;
    throw new Error(
      `DRAFT_POST_PUBLISH_ISOLATION_FAILED: ${error.message}. Inspect ${branch} in Expo before sharing.`,
    );
  }
}

export function requireReadyDestination(eas, phase, list = readEasPages) {
  if (!['before', 'after'].includes(phase))
    throw new Error('Invalid Ready OTA phase.');
  const branches = list(eas, 'branch:list', 50, (v) => v);
  inspectMainBranchInventory(branches, 'shared');
  const channels = list(eas, 'channel:list', 25, (v) => v?.currentPage);
  return requirePreviewChannels(branches, channels, true);
}

// Keep the existing import used by the cloud worker.
export { readEasPages };

export function verifySourceTree(worktreeRoot, head, execute = execFileSync) {
  if (!sha.test(head)) throw new Error('Invalid OTA source SHA.');
  const actual = String(
    execute('git', ['rev-parse', 'HEAD'], {
      cwd: worktreeRoot,
      encoding: 'utf8',
      timeout: 30_000,
    }),
  ).trim();
  if (actual !== head)
    throw new Error('OTA checkout differs from admitted HEAD.');
  const dirty = String(
    execute('git', ['status', '--porcelain=v1', '--untracked-files=normal'], {
      cwd: worktreeRoot,
      encoding: 'utf8',
      timeout: 30_000,
    }),
  ).trim();
  if (dirty) throw new Error('OTA checkout changed after admission.');
  const tree = String(
    execute('git', ['ls-tree', '-r', '-z', head], {
      cwd: worktreeRoot,
      encoding: 'utf8',
      timeout: 30_000,
      maxBuffer: 8 * 1024 * 1024,
    }),
  );
  if (
    !tree.endsWith('\0') ||
    tree
      .slice(0, -1)
      .split('\0')
      .some((entry) => {
        const match = /^(100644|100755) blob [0-9a-f]{40}\t(.+)$/.exec(entry);
        return (
          !match ||
          match[2]
            .split('/')
            .some((part) => !part || part === '.' || part === '..') ||
          /[\r\n\\]/.test(match[2])
        );
      })
  ) {
    throw new Error(
      'OTA source tree contains a symlink, submodule or unsafe path.',
    );
  }
}

function artifactFiles(dir) {
  const files = [];
  const visit = (relative) => {
    const absolute = join(dir, relative);
    const stat = lstatSync(absolute);
    if (stat.isSymbolicLink())
      throw new Error('OTA artifact contains a symlink.');
    if (stat.isDirectory()) {
      for (const name of readdirSync(absolute))
        visit(relative ? `${relative}/${name}` : name);
    } else if (stat.isFile()) {
      if (relative !== 'integrity.json') {
        files.push({
          path: relative,
          sha256: createHash('sha256')
            .update(readFileSync(absolute))
            .digest('hex'),
        });
      }
    } else {
      throw new Error('OTA artifact contains a nonregular file.');
    }
  };
  visit('');
  return files.sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0));
}

export function requireExactOtaFiles(dir, platform) {
  verifyOtaBundle(dir, platform);
  const metadata = JSON.parse(readFileSync(join(dir, 'metadata.json'), 'utf8'));
  const platforms = platform === 'all' ? ['android', 'ios'] : [platform];
  if (
    metadata.bundler !== 'metro' ||
    Object.keys(metadata.fileMetadata ?? {})
      .sort()
      .join(',') !== platforms.sort().join(',')
  ) {
    throw new Error('OTA export platform or bundler metadata differs.');
  }
  const expected = new Set(['metadata.json', 'source.json']);
  for (const target of platforms) {
    const item = metadata.fileMetadata[target];
    if (typeof item?.bundle !== 'string' || !Array.isArray(item.assets)) {
      throw new Error('Invalid OTA bundle metadata.');
    }
    expected.add(item.bundle);
    for (const asset of item.assets) expected.add(asset.path);
  }
  const actual = artifactFiles(dir).map((entry) => entry.path);
  if (
    actual.length !== expected.size ||
    actual.some((path) => !expected.has(path))
  ) {
    throw new Error('OTA artifact contains an unexpected or missing file.');
  }
}

export function recordArtifactIntegrity(dir) {
  requireExactOtaFiles(
    dir,
    JSON.parse(readFileSync(join(dir, 'source.json'), 'utf8')).platform,
  );
  const files = artifactFiles(dir);
  if (
    !files.some((file) => file.path === 'metadata.json') ||
    !files.some((file) => file.path === 'source.json')
  ) {
    throw new Error('OTA artifact metadata is incomplete.');
  }
  writeFileSync(
    join(dir, 'integrity.json'),
    JSON.stringify({ version: 1, files }) + '\n',
  );
  return files;
}

export function requireArtifactIntegrity(dir) {
  const recorded = JSON.parse(
    readFileSync(join(dir, 'integrity.json'), 'utf8'),
  );
  assert.equal(recorded?.version, 1, 'Unsupported OTA artifact manifest.');
  assert.deepEqual(
    recorded.files,
    artifactFiles(dir),
    'OTA artifact hashes or paths changed.',
  );
  requireExactOtaFiles(
    dir,
    JSON.parse(readFileSync(join(dir, 'source.json'), 'utf8')).platform,
  );
  return recorded.files;
}

export function prepareOtaBundle(
  worktreeRoot,
  outputDir,
  prNumber,
  head,
  base,
  operation,
  platform = 'all',
  { execute = execFileSync } = {},
) {
  otaBranch(operation, prNumber);
  verifySourceTree(worktreeRoot, head, execute);
  const project = requireRuntimeProject();
  const mobileDir = join(worktreeRoot, 'apps/mobile');
  const req = createRequire(join(mobileDir, 'package.json'));
  const cli = req.resolve('expo/bin/cli');
  const env = cleanEnvironment({
    ...project,
    TNYX_APP_VARIANT: 'preview',
    CI: 'false',
  });
  const config = JSON.parse(
    execute(process.execPath, [cli, 'config', '--type', 'public', '--json'], {
      cwd: mobileDir,
      env,
      encoding: 'utf8',
      timeout: 30_000,
    }),
  );
  requirePreviewConfig(config, project);
  const platforms = platform === 'all' ? ['android', 'ios'] : [platform];
  if (platforms.some((p) => !['android', 'ios'].includes(p))) {
    throw new Error('Invalid OTA platform.');
  }
  mkdirSync(outputDir, { recursive: true });
  execute(
    process.execPath,
    [
      cli,
      'export',
      ...platforms.flatMap((p) => ['--platform', p]),
      '--output-dir',
      outputDir,
    ],
    { cwd: mobileDir, env, stdio: 'inherit', timeout: 900_000 },
  );
  verifyOtaBundle(outputDir, platform);
  verifySourceTree(worktreeRoot, head, execute);
  writeFileSync(
    join(outputDir, 'source.json'),
    JSON.stringify({
      prNumber: String(prNumber),
      head,
      base,
      operation,
      branch: otaBranch(operation, prNumber),
      platform,
      sdkVersion: config.sdkVersion,
      runtimeVersion: `exposdk:${config.sdkVersion}`,
      projectId: project.EAS_PROJECT_ID,
      owner: project.EXPO_OWNER,
      slug: project.EXPO_SLUG,
    }) + '\n',
  );
  recordArtifactIntegrity(outputDir);
  return { sdkVersion: config.sdkVersion };
}

export function prepareDraftBundle(
  worktreeRoot,
  outputDir,
  prNumber,
  head,
  platform = 'all',
  options = {},
) {
  return prepareOtaBundle(
    worktreeRoot,
    outputDir,
    prNumber,
    head,
    undefined,
    'publish_draft_update',
    platform,
    options,
  );
}

export function requireDraftBundle(dir, prNumber, head, platform, projectId) {
  verifyOtaBundle(dir, platform);
  const source = JSON.parse(readFileSync(join(dir, 'source.json'), 'utf8'));
  if (
    source.prNumber !== String(prNumber) ||
    source.head !== head ||
    source.platform !== platform ||
    source.projectId !== projectId ||
    !/^\d+\.\d+\.\d+$/.test(source.sdkVersion ?? '') ||
    source.runtimeVersion !== `exposdk:${source.sdkVersion}`
  ) {
    throw new Error('Draft OTA artifact does not match selected PR snapshot.');
  }
  return source;
}

export function requireOtaBundle(
  dir,
  prNumber,
  head,
  base,
  operation,
  platform,
  project,
) {
  requireArtifactIntegrity(dir);
  const source = requireDraftBundle(
    dir,
    prNumber,
    head,
    platform,
    project.EAS_PROJECT_ID,
  );
  if (
    source.base !== base ||
    source.operation !== operation ||
    source.branch !== otaBranch(operation, prNumber) ||
    source.owner !== project.EXPO_OWNER ||
    source.slug !== project.EXPO_SLUG
  ) {
    throw new Error('OTA artifact identity differs from admitted source.');
  }
  return source;
}

export function formatOtaSummary(
  updates,
  number,
  head,
  platform,
  runtime,
  publisherHead,
  operation,
) {
  const branch = otaBranch(operation, number);
  const required = platform === 'all' ? ['android', 'ios'] : [platform];
  if (
    !sha.test(head) ||
    !sha.test(publisherHead ?? '') ||
    !Array.isArray(updates) ||
    new Set(updates.map((u) => String(u?.id).toLowerCase())).size !==
      updates.length ||
    updates
      .map((u) => u?.platform)
      .sort()
      .join(',') !== required.join(',') ||
    updates.some(
      (u) =>
        u.isRollBackToEmbedded === true ||
        u.branch !== branch ||
        u.gitCommitHash !== publisherHead ||
        u.runtimeVersion !== runtime ||
        !uuid.test(u.id ?? '') ||
        !uuid.test(u.group ?? ''),
    )
  ) {
    throw new Error('Expo reported OTA publication but verification failed.');
  }
  if (new Set(updates.map((update) => update.group)).size !== 1) {
    throw new Error(
      'Expo reported mixed update groups for one OTA publication.',
    );
  }
  return [
    `### ${operation === 'publish_update' ? 'Ready' : 'Draft'} PR OTA published`,
    '',
    `PR #${number} · bundle source \`${head}\` · ${operation === 'publish_update' ? 'preview' : 'isolated'} EAS branch \`${branch}\``,
    `Trusted publisher / EAS Git metadata: \`${publisherHead}\`. The artifact source above identifies the PR bundle.`,
    '',
    '| Platform | Runtime | Update ID | Group ID |',
    '| --- | --- | --- | --- |',
    ...updates.map(
      (u) =>
        `| ${u.platform} | \`${u.runtimeVersion}\` | \`${u.id}\` | \`${u.group}\` |`,
    ),
    '',
    operation === 'publish_update'
      ? 'Ready preview channel mapping verified. Physical device loading remains unverified.'
      : 'Isolated branch has no channel mapping. Physical device loading remains unverified.',
    '',
  ].join('\n');
}

export function formatDraftSummary(
  updates,
  number,
  head,
  platform,
  runtime,
  publisherHead,
) {
  return formatOtaSummary(
    updates,
    number,
    head,
    platform,
    runtime,
    publisherHead,
    'publish_draft_update',
  );
}

export function verifyPublishedOta(receipt, readback, message) {
  const identity = (updates) =>
    updates
      .map((update) => ({
        id: update?.id,
        group: update?.group,
        branch: update?.branch,
        platform: update?.platform,
        runtimeVersion: update?.runtimeVersion,
        gitCommitHash: update?.gitCommitHash,
      }))
      .sort((a, b) =>
        a.platform < b.platform ? -1 : a.platform > b.platform ? 1 : 0,
      );
  if (
    !Array.isArray(receipt) ||
    !Array.isArray(readback) ||
    readback.length !== receipt.length ||
    receipt.some((u) => u?.message !== undefined && u.message !== message) ||
    readback.some(
      (update) =>
        update?.message !== message || update.isRollBackToEmbedded === true,
    )
  ) {
    throw new Error('Expo published-update readback is missing or mismatched.');
  }
  assert.deepEqual(
    identity(readback),
    identity(receipt),
    'Expo published-update readback differs from the publication receipt.',
  );
}

export function requirePublicationExit(result, branch) {
  if (result?.error || result?.status !== 0) {
    throw new Error(
      `OTA publication outcome is unknown. Inspect ${branch} in Expo before any retry.`,
    );
  }
}

function ghApi(endpoint) {
  return JSON.parse(
    capture('gh', ['api', `repos/${repository}/${endpoint}`], {
      timeout: 30_000,
    }),
  );
}

export async function publishOta(args, dependencies = {}) {
  const {
    currentMain = requireCurrentMain,
    admit = selectOtaPreview,
    api = ghApi,
    verifyBundle = requireOtaBundle,
    authenticate = requireUpdateEnvironment,
    authenticateCard = requireHostedProject,
    readPages = readEasPages,
    execute = execFileSync,
    spawn = spawnSync,
    fileExists = existsSync,
    token = process.env.EXPO_TOKEN,
    delivery,
    emit = (summary) => {
      if (process.env.GITHUB_STEP_SUMMARY)
        appendFileSync(process.env.GITHUB_STEP_SUMMARY, summary);
      else console.log(summary);
    },
  } = dependencies;
  const publisherHead = currentMain();
  const [
    operation,
    inputDir,
    prNumber,
    expectedHead,
    expectedBase,
    platform = 'all',
  ] = args;
  const admittedDelivery = requireDeliveryContext(delivery);
  const project = admittedDelivery.primary;
  const { head, base } = admit(
    prNumber,
    operation,
    api,
    expectedHead,
    expectedBase,
    publisherHead,
  );
  const source = verifyBundle(
    inputDir,
    prNumber,
    head,
    base,
    operation,
    platform,
    project,
  );
  const eas = resolve(root, '.github/preview-eas-cli/node_modules/.bin/eas');
  if (!fileExists(eas)) {
    throw new Error('Install .github/preview-eas-cli first.');
  }
  const easEnv = cleanEnvironment({
    ...project,
    TNYX_APP_VARIANT: 'preview',
    ...(token ? { EXPO_TOKEN: token } : {}),
  });
  if (!token) throw new Error('Expo token unavailable in trusted publisher.');
  await authenticate(project, token);
  const branch = otaBranch(operation, prNumber);
  const listFn = (bin, cmd, limit, extract) =>
    readPages(bin, cmd, limit, extract, easEnv, resolve(root, 'apps/mobile'));
  if (admittedDelivery.mode === 'dedicated')
    await authenticateCard(admittedDelivery.card, token);
  const inventory = () => {
    const branches = listFn(eas, 'branch:list', 50, (v) => v);
    // OTA inspects the primary project, even when the Card has moved.
    const main = inspectMainBranchInventory(branches, 'shared');
    const channels = listFn(eas, 'channel:list', 25, (v) => v?.currentPage);
    const ready = requirePreviewChannels(
      branches,
      channels,
      operation === 'publish_update',
    );
    const target = branches.find((item) => item.name === branch);
    if (!main) return { branches, target, ready, main: null };
    const rows = inspectMainProvenance(main, {
      head: publisherHead,
      runtimeVersion: source.runtimeVersion,
      requireHead: false,
      execute,
      read: (args) =>
        readEasJson(eas, args, easEnv, resolve(root, 'apps/mobile'), execute),
    });
    return {
      branches,
      target,
      ready,
      main: {
        id: main.id,
        name: main.name,
        updates: rows.map((u) => u.id),
        group: rows[0].group,
        head: rows[0].gitCommitHash,
      },
    };
  };
  const before = inventory();
  // Inventory calls can take time: recheck both refs before publication.
  if (currentMain() !== publisherHead)
    throw new Error('Publisher main changed.');
  admit(prNumber, operation, api, head, base, publisherHead);
  const message = `TNYX ${operation === 'publish_update' ? 'Ready' : 'Draft'} PR #${prNumber} ${head}`;
  const result = spawn(
    eas,
    [
      'update',
      '--branch',
      branch,
      '--platform',
      platform,
      '--skip-bundler',
      '--input-dir',
      inputDir,
      '--environment',
      'preview',
      '--json',
      '--non-interactive',
      '--message',
      message,
    ],
    {
      cwd: resolve(root, 'apps/mobile'),
      env: easEnv,
      encoding: 'utf8',
      timeout: 300_000,
    },
  );
  requirePublicationExit(result, branch);
  let updates, summary, after;
  try {
    after = inventory();
    requireStableBranches(before.branches, after.branches, branch);
    if (after.ready !== before.ready)
      throw Error('Ready mapping changed during OTA publication.');
    assert.deepEqual(
      after.main,
      before.main,
      'Main changed during OTA publication.',
    );
    updates = JSON.parse(result.stdout || '[]');
    summary = formatOtaSummary(
      updates,
      prNumber,
      head,
      platform,
      source.runtimeVersion,
      publisherHead,
      operation,
    );
    const latest = latestBranchUpdates(
      after.target,
      updates.map((u) => u.platform),
      source.runtimeVersion,
    );
    requireNewUpdateGroup(before.branches, latest);
    if (
      latest.some(
        (u, i) =>
          u.id !== updates[i].id ||
          u.group !== updates[i].group ||
          (u.message !== undefined && u.message !== message) ||
          u.gitCommitHash !== publisherHead,
      )
    )
      throw Error('OTA branch differs from the reported group.');
    const readback = readEasJson(
      eas,
      ['update:view', updates[0].group, '--json'],
      easEnv,
      resolve(root, 'apps/mobile'),
      execute,
    );
    verifyPublishedOta(updates, readback, message);
    await authenticate(project, token);
    if (currentMain() !== publisherHead)
      throw new Error('Publisher main changed.');
    admit(prNumber, operation, api, head, base, publisherHead);
  } catch {
    throw Error(
      `OTA publication outcome not verified. Inspect ${branch} before retrying.`,
    );
  }
  emit(summary);
  return {
    summary,
    updates,
    branch,
    branchId: after.target.id,
    head,
    base,
    publisherHead,
  };
}

export function publishOtaCommand(args, env, dependencies) {
  return publishOta(args, {
    ...dependencies,
    delivery: requireAdmittedDelivery(env),
  });
}

if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  try {
    const [command, ...args] = process.argv.slice(2);
    if (command === 'select') {
      const main = requireCurrentMain();
      requireRuntimeProject();
      const [operation, prNumber, expectedHead, expectedBase] = args;
      const selected = selectOtaPreview(
        prNumber,
        operation,
        ghApi,
        expectedHead,
        expectedBase,
        main,
      );
      if (process.env.GITHUB_OUTPUT) {
        appendFileSync(
          process.env.GITHUB_OUTPUT,
          `head=${selected.head}\nbase=${selected.base}\n`,
        );
      } else {
        console.log(JSON.stringify(selected));
      }
    } else if (command === 'prepare') {
      const [
        operation,
        worktreeRoot,
        outputDir,
        prNumber,
        head,
        base,
        platform = 'all',
      ] = args;
      prepareOtaBundle(
        worktreeRoot,
        outputDir,
        prNumber,
        head,
        base,
        operation,
        platform,
      );
    } else if (command === 'publish') {
      await publishOtaCommand(args, process.env);
    } else {
      throw new Error(
        'Use select, prepare, or publish with an approved OTA operation.',
      );
    }
  } catch (error) {
    console.error(`OTA: ${error.message}`);
    process.exitCode = 1;
  }
}
