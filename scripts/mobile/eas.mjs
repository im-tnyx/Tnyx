import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { appendFileSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { cleanEnvironment, root } from './common.mjs';
import {
  requireCloudEnvironment,
  requireHostedProject,
  requirePreviewConfig,
  requireRuntimeProject,
} from './expo-identity.mjs';
import {
  verifySourceTree,
  readEasPages,
  requireReadyDestination,
} from './draft-preview.mjs';
import { currentPreviewSource } from './preview-source.mjs';

const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
export function verifyBuilds(builds, { head, platform, project }) {
  const targets = platform === 'all' ? ['android', 'ios'] : [platform];
  if (!Array.isArray(builds) || builds.length !== targets.length)
    throw Error('Incomplete cloud build set.');
  return targets.map((target) => {
    const b = builds.find((item) => item?.platform === target.toUpperCase());
    const artifact =
      b?.artifacts?.applicationArchiveUrl || b?.artifacts?.buildUrl;
    if (
      !b ||
      !uuid.test(b.id) ||
      b.status !== 'FINISHED' ||
      b.gitCommitHash !== head ||
      b.app?.id !== project.EAS_PROJECT_ID ||
      b.app.slug !== project.EXPO_SLUG ||
      b.app.ownerAccount?.name !== project.EXPO_OWNER ||
      b.buildProfile !== 'preview' ||
      b.appIdentifier !== 'dev.tnyx.preview' ||
      b.updateChannel?.name !== 'tnyx-preview' ||
      (target === 'ios'
        ? b.isForIosSimulator !== true ||
          !['SIMULATOR', 'INTERNAL'].includes(b.distribution)
        : b.distribution !== 'INTERNAL') ||
      typeof artifact !== 'string' ||
      new URL(artifact).protocol !== 'https:'
    )
      throw Error('Completed preview artifact or build identity differs.');
    return {
      platform: target,
      id: b.id,
      status: b.status,
      head,
      profile: b.buildProfile,
      details: `https://expo.dev/accounts/${project.EXPO_OWNER}/projects/${project.EXPO_SLUG}/builds/${b.id}`,
    };
  });
}

// Public Expo artifact URLs can redirect to signed storage. Never forward a token or log the URL.
export async function inspectDownload(initial, platform, request = fetch) {
  const deadline = AbortSignal.timeout(240_000);
  let url = new URL(initial);
  for (let hop = 0; hop < 5; hop++) {
    if (
      url.protocol !== 'https:' ||
      url.username ||
      url.password ||
      url.port ||
      (!['expo.dev', 'www.expo.dev', 'storage.googleapis.com'].includes(
        url.hostname,
      ) &&
        !url.hostname.endsWith('.eascdn.net'))
    )
      throw Error('Unsupported Expo artifact download host.');
    const res = await request(url, { redirect: 'manual', signal: deadline });
    if ([301, 302, 303, 307, 308].includes(res.status)) {
      const location = res.headers.get('location');
      await res.body?.cancel();
      if (!location) throw Error('Incomplete Expo artifact redirect.');
      url = new URL(location, url);
      continue;
    }
    if (res.status !== 200 || !res.body)
      throw Error('Expo artifact download unavailable.');
    let size = 0,
      magic = Buffer.alloc(0);
    const digest = createHash('sha256');
    for await (const part of res.body) {
      size += part.length;
      if (size > 1024 ** 3)
        throw Error('Expo artifact exceeds download limit.');
      if (magic.length < 4)
        magic = Buffer.concat([magic, part.subarray(0, 4 - magic.length)]);
      digest.update(part);
    }
    if (
      size < 4 ||
      (platform === 'android'
        ? magic.toString('hex') !== '504b0304'
        : magic.subarray(0, 2).toString('hex') !== '1f8b')
    )
      throw Error('Unexpected APK or simulator archive format.');
    return { size, sha256: digest.digest('hex') };
  }
  throw Error('Too many Expo artifact redirects.');
}

async function build(sourceRoot) {
  const { head } = currentPreviewSource();
  if (
    head !== process.env.APPROVED_HEAD ||
    sourceRoot !== resolve(root, '_cloud_src')
  )
    throw Error('Protected SHA approval or exact cloud checkout missing.');
  verifySourceTree(sourceRoot, head);
  const cwd = resolve(sourceRoot, 'apps/mobile'),
    project = requireRuntimeProject();
  const clean = cleanEnvironment({ ...project, TNYX_APP_VARIANT: 'preview' });
  const cli = createRequire(resolve(cwd, 'package.json')).resolve(
    'expo/bin/cli',
  );
  const read = (file, args, env, timeout = 60_000) => {
    try {
      return JSON.parse(
        execFileSync(file, args, {
          cwd,
          env,
          encoding: 'utf8',
          timeout,
          maxBuffer: 8 * 1024 * 1024,
          stdio: ['ignore', 'pipe', 'pipe'],
        }),
      );
    } catch {
      throw Error(
        'Expo command did not return a verified result. Inspect the project build history before retrying.',
      );
    }
  };
  requirePreviewConfig(
    read(
      process.execPath,
      [cli, 'config', '--type', 'public', '--json'],
      clean,
    ),
    project,
  );
  const profile = JSON.parse(readFileSync(resolve(cwd, 'eas.json'))).build
    .preview;
  if (
    profile.environment !== 'preview' ||
    profile.distribution !== 'internal' ||
    profile.channel !== 'tnyx-preview' ||
    profile.ios?.simulator !== true ||
    profile.android?.buildType !== 'apk'
  )
    throw Error('Unexpected cloud preview profile.');
  const token = process.env.EXPO_TOKEN;
  await requireCloudEnvironment(project, token);
  const env = { ...clean, EXPO_TOKEN: token };
  const eas = resolve(root, '.github/preview-eas-cli/node_modules/.bin/eas');
  const inventory = (bin, cmd, limit, extract) =>
    readEasPages(bin, cmd, limit, extract, env, resolve(root, 'apps/mobile'));
  requireReadyDestination(eas, 'before', inventory);
  currentPreviewSource();
  verifySourceTree(sourceRoot, head);
  const platform = process.env.PLATFORM;
  const builds = read(
    eas,
    [
      'build',
      '--profile',
      'preview',
      '--platform',
      platform,
      '--freeze-credentials',
      '--wait',
      '--json',
      '--non-interactive',
    ],
    env,
    80 * 60_000,
  );
  const expected = { head, platform, project };
  const receipts = verifyBuilds(builds, expected);
  const readback = receipts.map(({ id }) =>
    read(eas, ['build:view', id, '--json'], env),
  );
  const confirmed = verifyBuilds(readback, expected);
  if (JSON.stringify(receipts) !== JSON.stringify(confirmed))
    throw Error('Cloud build readback differs.');
  requireReadyDestination(eas, 'after', inventory);
  for (const receipt of confirmed) {
    const { artifacts } = readback.find((b) => b.id === receipt.id);
    Object.assign(
      receipt,
      await inspectDownload(
        artifacts.applicationArchiveUrl || artifacts.buildUrl,
        receipt.platform,
      ),
    );
  }
  await requireHostedProject(project, token);
  currentPreviewSource();
  appendFileSync(
    process.env.GITHUB_STEP_SUMMARY,
    confirmed
      .map(
        (b) =>
          `- [${b.platform} preview artifact](${b.details}) · ${b.status} · ${b.size} bytes · SHA-256 ${b.sha256} · \`${head}\``,
      )
      .join('\n') + '\n',
  );
}
if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
)
  await build(resolve(process.argv[2]));
