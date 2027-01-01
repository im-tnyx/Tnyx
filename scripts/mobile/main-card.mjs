import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { createHash, randomUUID } from 'node:crypto';
import {
  appendFileSync,
  existsSync,
  lstatSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  writeFileSync,
} from 'node:fs';
import { createRequire } from 'node:module';
import { isAbsolute, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { cleanEnvironment, mobile, repository, root } from './common.mjs';
import {
  admittedDelivery,
  requireUpdateEnvironment,
  requirePreviewConfig,
  requireDeliveryContext,
} from './expo-identity.mjs';
import {
  readEasJson,
  readEasPages,
  requireNewUpdateGroup,
  requireModeBranchInventory,
  requirePreviewChannels,
  requireStableBranches,
} from './publication-coordination.mjs';

const sha = /^[0-9a-f]{40}$/;
const uuid =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const cardBranch =
  /^expo-go-preview(?:-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})?$/;

// P02 inventory primitive. Callers must establish project identity and branch
// provenance independently before using a returned branch for publication.
export function inspectMainBranchInventory(branches, mode) {
  if (!['shared', 'dedicated'].includes(mode) || !Array.isArray(branches)) {
    throw Error('Invalid Main branch inventory or delivery mode.');
  }
  requireModeBranchInventory(branches, mode);
  const names = new Set();
  const ids = new Set();
  for (const item of branches) {
    if (
      !item ||
      typeof item.name !== 'string' ||
      !item.name ||
      !uuid.test(item.id ?? '') ||
      !Array.isArray(item.updates) ||
      names.has(item.name) ||
      ids.has(item.id.toLowerCase())
    ) {
      throw Error('Malformed or ambiguous Main branch inventory.');
    }
    names.add(item.name);
    ids.add(item.id.toLowerCase());
  }
  const candidates = branches.filter((item) => cardBranch.test(item.name));
  if (candidates.length > 1) throw Error('Multiple Main branches.');
  if (mode === 'dedicated' && branches.length !== candidates.length) {
    throw Error('Dedicated card project contains unrelated branches.');
  }
  return candidates[0] ?? null;
}

// Compare the service's latest per-platform rows with the requested group.
// A group lookup alone does not establish which update the branch now serves.
export function latestBranchUpdates(entry, platforms, runtimeVersion) {
  if (!entry || !Array.isArray(entry.updates) || !entry.updates.length)
    throw Error('Missing branch update provenance.');
  const rows = platforms.map((platform) =>
    entry.updates.find((u) => String(u?.platform).toLowerCase() === platform),
  );
  if (
    rows.some(
      (u) =>
        !u ||
        !uuid.test(u.id ?? '') ||
        !uuid.test(u.group ?? '') ||
        u.runtime?.version !== runtimeVersion ||
        !sha.test(u.gitCommitHash ?? '') ||
        u.isGitWorkingTreeDirty !== false ||
        u.isRollBackToEmbedded === true ||
        (u.environment != null && u.environment !== 'preview') ||
        u.rolloutControlUpdate != null ||
        (u.rolloutPercentage != null && u.rolloutPercentage !== 100) ||
        u.branch?.id !== entry.id ||
        u.branch?.name !== entry.name ||
        typeof u.actor?.id !== 'string' ||
        !u.actor.id.trim() ||
        u.actor.id !== rows[0].actor.id ||
        u.group !== rows[0].group ||
        u.gitCommitHash !== rows[0].gitCommitHash,
    ) ||
    new Set(rows.map((u) => u.id.toLowerCase())).size !== rows.length
  )
    throw Error('Branch update provenance is incomplete or conflicting.');
  // Older groups are expected. The selected group and each of its immutable
  // IDs must, however, appear only in the reconciled platform rows.
  const selectedIds = new Set(rows.map((u) => u.id.toLowerCase()));
  const group = rows[0].group.toLowerCase();
  const related = entry.updates.filter(
    (u) =>
      selectedIds.has(String(u?.id).toLowerCase()) ||
      String(u?.group).toLowerCase() === group,
  );
  if (related.length !== rows.length)
    throw Error('Ambiguous recent branch update records.');
  return rows;
}

export function inspectMainProvenance(
  entry,
  { head, runtimeVersion, requireHead, execute, read },
) {
  const rows = latestBranchUpdates(entry, ['android', 'ios'], runtimeVersion);
  if (requireHead && rows[0].gitCommitHash !== head)
    throw Error('Main update source differs.');
  // Only accept prior commits whose ancestry the trusted checkout can prove.
  if (rows[0].gitCommitHash !== head)
    execute(
      'git',
      ['merge-base', '--is-ancestor', rows[0].gitCommitHash, head],
      {
        cwd: root,
        env: cleanEnvironment({ GIT_TERMINAL_PROMPT: '0' }),
        timeout: 30000,
        stdio: ['ignore', 'pipe', 'pipe'],
      },
    );
  const message = `TNYX main ${rows[0].gitCommitHash} Expo Go`;
  const view = read(['update:view', rows[0].group, '--json']);
  if (
    !Array.isArray(view) ||
    view.length !== 2 ||
    rows.some((u) => u.message !== undefined && u.message !== message) ||
    view.some((u) => u?.message !== undefined && u.message !== message) ||
    rows.some(
      (u) =>
        !view.some(
          (v) =>
            v.id === u.id &&
            v.isRollBackToEmbedded !== true &&
            v.group === u.group &&
            v.branch === entry.name &&
            v.gitCommitHash === u.gitCommitHash &&
            v.runtimeVersion === u.runtime.version &&
            String(v.platform).toLowerCase() ===
              String(u.platform).toLowerCase(),
        ),
    )
  )
    throw Error('Main update group readback differs.');
  return rows;
}

export function mainPreviewQrLinks(projectId, branchId, groupId) {
  if (
    ![projectId, branchId, groupId].every((value) => uuid.test(value ?? ''))
  ) {
    throw Error('Invalid verified preview identifier.');
  }
  const branch = new URL('https://qr.expo.dev/eas-update');
  branch.searchParams.set('projectId', projectId);
  branch.searchParams.set('branchId', branchId);
  const group = new URL('https://qr.expo.dev/eas-update');
  group.searchParams.set('projectId', projectId);
  group.searchParams.set('groupId', groupId);
  return { branch: branch.href, group: group.href };
}

export function verifyMainSource(
  expectedHead,
  execute = execFileSync,
  context = process.env,
) {
  const env = cleanEnvironment({ GIT_TERMINAL_PROMPT: '0' });
  const git = (...args) =>
    String(
      execute('git', args, {
        cwd: root,
        env,
        encoding: 'utf8',
        timeout: 30_000,
        stdio: ['ignore', 'pipe', 'pipe'],
      }),
    ).trim();
  const head = git('rev-parse', 'HEAD');
  if (
    !sha.test(head) ||
    (expectedHead !== undefined && expectedHead !== head)
  ) {
    throw Error('Main card checkout does not match the selected commit.');
  }
  if (
    context.GITHUB_ACTIONS === 'true' &&
    (context.GITHUB_REPOSITORY !== repository ||
      context.GITHUB_EVENT_NAME !== 'push' ||
      context.GITHUB_REF !== 'refs/heads/main' ||
      context.GITHUB_SHA !== head)
  ) {
    throw Error('Automatic card publication requires an exact Tnyx main push.');
  }
  if (git('status', '--porcelain=v1', '--untracked-files=normal')) {
    throw Error('Save local changes before publishing the main Projects card.');
  }
  const origin = git('remote', 'get-url', 'origin').replace(/\.git$/, '');
  if (
    ![
      `https://github.com/${repository}`,
      `git@github.com:${repository}`,
      `ssh://git@github.com/${repository}`,
    ].includes(origin)
  ) {
    throw Error('Unexpected card source repository.');
  }
  const remote = git('ls-remote', '--refs', 'origin', 'refs/heads/main').split(
    /\s+/,
  );
  if (
    remote.length !== 2 ||
    !sha.test(remote[0]) ||
    remote[1] !== 'refs/heads/main'
  ) {
    throw Error('Unable to verify the latest main commit.');
  }
  if (remote[0] !== head) {
    const error = Error(
      'Main moved or this is a PR checkout. Publish the latest clean main commit.',
    );
    error.code = 'STALE_MAIN';
    throw error;
  }
  return head;
}

export function verifyOtaBundle(dir, platform = 'all') {
  let bytes = 0;
  let count = 0;
  const scan = (path) => {
    const stat = lstatSync(path);
    assert(!stat.isSymbolicLink(), 'OTA bundle cannot contain symlinks');
    if (stat.isDirectory()) {
      for (const name of readdirSync(path)) scan(join(path, name));
    } else {
      assert(stat.isFile(), 'Nonregular OTA file');
      bytes += stat.size;
      count++;
    }
    assert(
      bytes <= 536_870_912 && count <= 10_000,
      'OTA bundle exceeds limits',
    );
  };
  scan(dir);
  const metadata = JSON.parse(readFileSync(join(dir, 'metadata.json'), 'utf8'));
  const platforms = platform === 'all' ? ['android', 'ios'] : [platform];
  assert(platforms.every((p) => ['android', 'ios'].includes(p)));
  for (const p of platforms) {
    const files = metadata.fileMetadata?.[p];
    assert(
      files && typeof files.bundle === 'string' && Array.isArray(files.assets),
      'Missing platform export',
    );
    for (const path of [files.bundle, ...files.assets.map((a) => a.path)]) {
      assert(
        typeof path === 'string' &&
          path &&
          !isAbsolute(path) &&
          !path.includes('\\') &&
          path
            .split('/')
            .every((part) => part && part !== '.' && part !== '..'),
        'Unsafe OTA metadata path',
      );
      assert(lstatSync(join(dir, path)).isFile(), 'Missing OTA asset');
    }
  }
}

function preparedCardFiles(dir) {
  const metadata = JSON.parse(readFileSync(join(dir, 'metadata.json'), 'utf8'));
  const expected = new Set(['metadata.json']);
  for (const platform of ['android', 'ios']) {
    const item = metadata.fileMetadata?.[platform];
    for (const path of [
      item?.bundle,
      ...(item?.assets ?? []).map((asset) => asset.path),
    ]) {
      if (typeof path !== 'string') throw Error('Invalid main-card asset.');
      expected.add(path);
    }
  }
  const files = [];
  const visit = (relative) => {
    const path = join(dir, relative);
    const stat = lstatSync(path);
    if (stat.isSymbolicLink())
      throw Error('Main-card artifact contains a symlink.');
    if (stat.isDirectory()) {
      for (const name of readdirSync(path))
        visit(relative ? `${relative}/${name}` : name);
    } else if (stat.isFile() && relative !== 'source.json') {
      if (!expected.has(relative))
        throw Error('Main-card artifact contains an unexpected file.');
      files.push({
        path: relative,
        sha256: createHash('sha256').update(readFileSync(path)).digest('hex'),
      });
    } else if (!stat.isFile()) {
      throw Error('Main-card artifact contains a nonregular file.');
    }
  };
  visit('');
  files.sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0));
  if (files.length !== expected.size)
    throw Error('Main-card artifact is incomplete.');
  return files;
}

export function selectCardBranch(
  branches,
  platform = 'all',
  fresh = () => `expo-go-preview-${randomUUID()}`,
) {
  if (
    !Array.isArray(branches) ||
    branches.some(
      (b) => !b || typeof b.name !== 'string' || !Array.isArray(b.updates),
    )
  ) {
    throw Error('Invalid Expo Go branch inventory.');
  }
  if (!['all', 'android', 'ios'].includes(platform)) {
    throw Error('Invalid Expo Go platform.');
  }
  if (branches.length === 1 && cardBranch.test(branches[0]?.name ?? ''))
    return branches[0].name;
  if (branches.length !== 0) {
    throw Error(
      'Card-only project requires zero branches or one existing card branch; ordering is unverified.',
    );
  }
  if (platform !== 'all') throw Error('Projects card needs --platform all.');
  const branch = fresh();
  if (!cardBranch.test(branch) || branches.some((b) => b.name === branch)) {
    throw Error('Unable to choose a fresh Expo Go preview branch.');
  }
  return branch;
}

export function verifyCardLaunch(branches, branch, platform, sdkVersion, head) {
  if (
    !Array.isArray(branches) ||
    !cardBranch.test(branch) ||
    branches.length !== 1 ||
    branches[0]?.name !== branch ||
    !Array.isArray(branches[0]?.updates)
  ) {
    throw Error(
      'Expo Go Projects card does not select the published SDK branch first.',
    );
  }
  const platforms = platform === 'all' ? ['android', 'ios'] : [platform];
  const updates = platforms.map((target) => {
    const update = branches[0].updates.find(
      (u) => String(u?.platform).toLowerCase() === target,
    );
    if (
      !uuid.test(update?.id ?? '') ||
      !uuid.test(update?.group ?? '') ||
      update?.runtime?.version !== `exposdk:${sdkVersion}` ||
      (head !== undefined &&
        (update.gitCommitHash !== head ||
          update.isGitWorkingTreeDirty !== false))
    ) {
      throw Error(`First branch lacks a compatible ${target} Expo Go update.`);
    }
    return {
      platform: target,
      id: update.id,
      group: update.group,
      runtime: update.runtime.version,
    };
  });
  if (new Set(updates.map((update) => update.group)).size !== 1)
    throw Error('Main card platforms differ in update group.');
  return updates;
}

function readExpoPublicConfig(project, execute = execFileSync) {
  const req = createRequire(join(mobile, 'package.json'));
  const cli = req.resolve('expo/bin/cli');
  const env = cleanEnvironment({
    ...project,
    TNYX_APP_VARIANT: 'preview',
    CI: 'false',
  });
  const config = JSON.parse(
    execute(process.execPath, [cli, 'config', '--type', 'public', '--json'], {
      cwd: mobile,
      env,
      encoding: 'utf8',
      timeout: 30_000,
    }),
  );
  requirePreviewConfig(config, project);
  return { cli, config, env };
}

export function recordPreparedCard(
  dir,
  head,
  sdkVersion,
  project,
  execute = execFileSync,
  delivery,
) {
  const actual = String(
    execute('git', ['rev-parse', 'HEAD'], {
      cwd: root,
      encoding: 'utf8',
      timeout: 30_000,
    }),
  ).trim();
  const dirty = String(
    execute('git', ['status', '--porcelain=v1', '--untracked-files=normal'], {
      cwd: root,
      encoding: 'utf8',
      timeout: 30_000,
    }),
  ).trim();
  if (
    !sha.test(head) ||
    actual !== head ||
    dirty ||
    !/^\d+\.\d+\.\d+$/.test(sdkVersion) ||
    !uuid.test(project?.EAS_PROJECT_ID ?? '')
  ) {
    throw Error('Prepared card source, SDK or project ID is invalid.');
  }
  verifyOtaBundle(dir, 'all');
  const files = preparedCardFiles(dir);
  writeFileSync(
    join(dir, 'source.json'),
    JSON.stringify({
      head,
      sdkVersion,
      runtimeVersion: `exposdk:${sdkVersion}`,
      projectId: project.EAS_PROJECT_ID,
      owner: project.EXPO_OWNER,
      slug: project.EXPO_SLUG,
      ...(delivery && { mode: delivery.mode, primary: delivery.primary }),
      files,
    }) + '\n',
  );
}

export function requirePreparedCard(dir, head, sdkVersion, project, delivery) {
  verifyOtaBundle(dir, 'all');
  const source = JSON.parse(readFileSync(join(dir, 'source.json'), 'utf8'));
  if (delivery) {
    assert.equal(source.mode, delivery.mode, 'Prepared delivery mode differs.');
    assert.deepEqual(
      source.primary,
      delivery.primary,
      'Prepared primary project differs.',
    );
  }
  if (
    source.head !== head ||
    source.sdkVersion !== sdkVersion ||
    source.projectId !== project.EAS_PROJECT_ID ||
    source.owner !== project.EXPO_OWNER ||
    source.slug !== project.EXPO_SLUG ||
    source.runtimeVersion !== `exposdk:${sdkVersion}`
  ) {
    throw Error(
      'Prepared card artifact differs from the selected main source or SDK.',
    );
  }
  assert.deepEqual(
    source.files,
    preparedCardFiles(dir),
    'Prepared main-card artifact hashes changed.',
  );
}

export function prepareMainCard(outputDir, { execute = execFileSync } = {}) {
  const delivery = admittedDelivery(process.env);
  const project = delivery.card;
  if (!project) throw Error('Main preparation is disabled.');
  const { cli, config, env } = readExpoPublicConfig(project, execute);
  const head = String(
    execute('git', ['rev-parse', 'HEAD'], {
      cwd: root,
      env: cleanEnvironment({ GIT_TERMINAL_PROMPT: '0' }),
      encoding: 'utf8',
      timeout: 30_000,
    }),
  ).trim();
  mkdirSync(outputDir, { recursive: true });
  execute(
    process.execPath,
    [
      cli,
      'export',
      '--platform',
      'android',
      '--platform',
      'ios',
      '--output-dir',
      outputDir,
    ],
    { cwd: mobile, env, stdio: 'inherit', timeout: 900_000 },
  );
  recordPreparedCard(
    outputDir,
    head,
    config.sdkVersion,
    project,
    execute,
    delivery,
  );
  return { head, sdkVersion: config.sdkVersion };
}

export async function publishMainCard(
  inputDir,
  expectedHead,
  {
    execute = execFileSync,
    spawn = spawnSync,
    cliExists = existsSync,
    verifySource = verifyMainSource,
    readConfig = readExpoPublicConfig,
    verifyProject = requireUpdateEnvironment,
    token = process.env.EXPO_TOKEN,
    delivery,
  } = {},
) {
  const { mode, card } = requireDeliveryContext(delivery);
  if (mode === 'disabled') return { mode, skipped: true };
  const head = verifySource(expectedHead, execute, process.env);
  const { config } = readConfig(card, execute);
  requirePreparedCard(inputDir, head, config.sdkVersion, card, delivery);
  if (!token) throw Error('Expo token unavailable in trusted publisher.');
  await verifyProject(card, token);
  const eas = join(root, '.github/preview-eas-cli/node_modules/.bin/eas');
  if (!cliExists(eas)) throw Error('Pinned EAS CLI unavailable.');
  const env = cleanEnvironment({
    ...card,
    TNYX_APP_VARIANT: 'preview',
    EXPO_TOKEN: token,
  });
  const read = (args) => readEasJson(eas, args, env, mobile, execute);
  const pages = (command, size, extract) =>
    readEasPages(eas, command, size, extract, env, mobile, execute);
  const list = () => pages('branch:list', 50, (v) => v);
  const channels = () => pages('channel:list', 25, (v) => v?.currentPage);
  const before = list();
  const existing = inspectMainBranchInventory(before, delivery.mode);
  const branch = existing?.name ?? 'expo-go-preview';
  const ready = requirePreviewChannels(before, channels());
  const confirmChannels = (inventory) => {
    if (requirePreviewChannels(inventory, channels()) !== ready)
      throw Error('Ready mapping changed during Main publication.');
  };
  const inspect = (entry, requireHead) =>
    inspectMainProvenance(entry, {
      head,
      runtimeVersion: `exposdk:${config.sdkVersion}`,
      requireHead,
      execute,
      read,
    });
  let rows = existing ? inspect(existing, false) : null;
  verifySource(head, execute, process.env);
  const unchanged = Boolean(rows && rows[0].gitCommitHash === head);
  if (!unchanged) {
    const result = spawn(
      eas,
      [
        'update',
        '--branch',
        branch,
        '--platform',
        'all',
        '--skip-bundler',
        '--input-dir',
        inputDir,
        '--environment',
        'preview',
        '--json',
        '--non-interactive',
        '--message',
        `TNYX main ${head} Expo Go`,
      ],
      { cwd: mobile, env, encoding: 'utf8', timeout: 300000 },
    );
    if (result.error || result.status !== 0)
      throw Error(
        `Publication outcome unknown. Inspect ${branch} before retrying.`,
      );
    try {
      const published = JSON.parse(result.stdout);
      const inventory = list();
      const after = inspectMainBranchInventory(inventory, delivery.mode);
      requireStableBranches(before, inventory, branch);
      if (
        !after ||
        after.name !== branch ||
        (existing && after.id !== existing.id)
      )
        throw Error('Main branch identity changed.');
      confirmChannels(inventory);
      rows = inspect(after, true);
      requireNewUpdateGroup(before, rows);
      if (
        !Array.isArray(published) ||
        published.length !== 2 ||
        rows.some(
          (u) =>
            !published.some(
              (v) =>
                v?.id === u.id &&
                (v.message === undefined ||
                  v.message === `TNYX main ${head} Expo Go`) &&
                v.isRollBackToEmbedded !== true &&
                v.group === u.group &&
                v.branch === branch &&
                v.gitCommitHash === head &&
                v.runtimeVersion === u.runtime.version &&
                String(v.platform).toLowerCase() ===
                  String(u.platform).toLowerCase(),
            ),
        )
      )
        throw Error('Publication result differs from readback.');
      await verifyProject(card, token);
      verifySource(head, execute, process.env);
      return {
        mode: delivery.mode,
        project: card,
        head,
        branch,
        branchId: after.id,
        updates: rows,
        unchanged,
        links: mainPreviewQrLinks(card.EAS_PROJECT_ID, after.id, rows[0].group),
      };
    } catch {
      throw Error(
        `Publication outcome not verified. Inspect ${branch} before retrying.`,
      );
    }
  }
  const inventory = list();
  const current = inspectMainBranchInventory(inventory, delivery.mode);
  requireStableBranches(before, inventory, branch);
  confirmChannels(inventory);
  const confirmed = inspect(current, true);
  if (
    confirmed.some((u, i) => u.id !== rows[i].id || u.group !== rows[i].group)
  )
    throw Error('Main update changed during verification.');
  await verifyProject(card, token);
  verifySource(head, execute, process.env);
  return {
    mode: delivery.mode,
    project: card,
    head,
    branch,
    branchId: existing.id,
    updates: rows,
    unchanged,
    links: mainPreviewQrLinks(card.EAS_PROJECT_ID, existing.id, rows[0].group),
  };
}

export function formatMainCardSummary({
  head,
  branch,
  updates,
  unchanged,
  mode,
  project,
  branchId,
  links,
}) {
  if (mode !== undefined) {
    if (
      !['shared', 'dedicated'].includes(mode) ||
      !sha.test(head) ||
      !cardBranch.test(branch) ||
      !uuid.test(branchId ?? '') ||
      !project ||
      !uuid.test(project.EAS_PROJECT_ID ?? '') ||
      !Array.isArray(updates) ||
      updates.length !== 2 ||
      new Set(updates.map((u) => String(u.platform).toLowerCase())).size !==
        2 ||
      !['android', 'ios'].every((p) =>
        updates.some((u) => String(u.platform).toLowerCase() === p),
      ) ||
      updates.some(
        (u) =>
          !uuid.test(u.id ?? '') ||
          !uuid.test(u.group ?? '') ||
          u.group !== updates[0].group ||
          !/^exposdk:\d+\.\d+\.\d+$/.test(u.runtime?.version ?? ''),
      ) ||
      links?.branch !==
        mainPreviewQrLinks(project.EAS_PROJECT_ID, branchId, updates[0].group)
          .branch ||
      links?.group !==
        mainPreviewQrLinks(project.EAS_PROJECT_ID, branchId, updates[0].group)
          .group
    )
      throw Error('Invalid verified Main preview receipt.');
    return [
      '### Verified Main Preview',
      `Mode: ${mode}; project: @${project.EXPO_OWNER}/${project.EXPO_SLUG} (${project.EAS_PROJECT_ID}).`,
      `Commit: ${head}; branch: ${branch} (${branchId}); ${unchanged ? 'already current' : 'newly published'}.`,
      ...updates.map(
        (u) =>
          `- ${u.platform}: ${u.id}, runtime ${u.runtime.version}, group ${u.group}`,
      ),
      `[Latest branch QR](${links.branch}) · [Exact group QR](${links.group})`,
      mode === 'shared'
        ? 'Native Expo Go Projects Card branch selection is not verified.'
        : 'Device acceptance remains unverified.',
    ].join('\n');
  }
  if (
    !sha.test(head) ||
    !cardBranch.test(branch) ||
    !Array.isArray(updates) ||
    updates.length !== 2 ||
    updates
      .map((u) => u.platform)
      .sort()
      .join(',') !== 'android,ios' ||
    updates.some(
      (u) =>
        !uuid.test(u.id) ||
        !uuid.test(u.group) ||
        !/^exposdk:\d+\.\d+\.\d+$/.test(u.runtime),
    )
  ) {
    throw Error('Invalid main card publication summary.');
  }
  return [
    '### TNYX Projects card aligned with main',
    '',
    `Commit: \`${head}\`. Branch: \`${branch}\`. ${unchanged ? 'Already current; no duplicate publication.' : 'SDK preview published.'}`,
    '',
    '| Platform | Runtime | Update ID | Group ID |',
    '| --- | --- | --- | --- |',
    ...updates.map(
      (u) => `| ${u.platform} | ${u.runtime} | ${u.id} | ${u.group} |`,
    ),
    '',
    'Refresh/reopen Expo Go to load the published main preview. Native QA APKs and Codespaces are separate.',
    '',
  ].join('\n');
}

export function publishMainCommand(dir, env, dependencies) {
  return publishMainCard(dir, env.GITHUB_SHA, {
    ...dependencies,
    delivery: admittedDelivery(env),
  });
}

const command = process.argv[2];
const targetDir = process.argv[3];
if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  try {
    if (command === 'prepare') {
      assert(targetDir, 'Missing output directory');
      prepareMainCard(targetDir);
    } else if (command === 'check-stale') {
      try {
        if (!admittedDelivery(process.env).card)
          throw Error('Main publication is disabled.');
        verifyMainSource(process.env.GITHUB_SHA);
        if (process.env.GITHUB_OUTPUT)
          appendFileSync(process.env.GITHUB_OUTPUT, 'publish=true\n');
      } catch (error) {
        if (error.code !== 'STALE_MAIN') throw error;
        if (process.env.GITHUB_OUTPUT)
          appendFileSync(process.env.GITHUB_OUTPUT, 'publish=false\n');
        if (process.env.GITHUB_STEP_SUMMARY)
          appendFileSync(
            process.env.GITHUB_STEP_SUMMARY,
            'Skipped an obsolete main push; a newer main revision owns the card.\n',
          );
      }
    } else if (command === 'publish') {
      assert(targetDir, 'Missing input directory');
      const summary = await publishMainCommand(targetDir, process.env);

      const markdown = summary.skipped
        ? 'Automatic Main publication disabled.'
        : formatMainCardSummary(summary);
      if (process.env.GITHUB_STEP_SUMMARY)
        appendFileSync(process.env.GITHUB_STEP_SUMMARY, markdown);
      else console.log(markdown);
    } else {
      throw Error('Use prepare <dir>, check-stale, or publish <dir>');
    }
  } catch (error) {
    console.error('Expo Go main card: ' + error.message);
    process.exitCode = 1;
  }
}
