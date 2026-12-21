import { resolve } from 'node:path';
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import {
  root,
  mobile,
  run,
  cleanEnvironment,
  requireCurrentMain,
} from './common.mjs';
import {
  requireHostedProject,
  requirePreviewConfig,
  requireRuntimeProject,
} from './expo-identity.mjs';

const operation = process.argv[2];
if (operation !== 'build')
  throw new Error(
    'Only the trusted main build operation is supported here; use EAS Preview for PR OTA.',
  );
requireCurrentMain();
if (!process.env.EXPO_TOKEN)
  throw new Error('Expo token unavailable in trusted publisher.');
const project = requireRuntimeProject();
const expoCli = createRequire(resolve(mobile, 'package.json')).resolve(
  'expo/bin/cli',
);
const config = JSON.parse(
  execFileSync(
    process.execPath,
    [expoCli, 'config', '--type', 'public', '--json'],
    {
      cwd: mobile,
      env: cleanEnvironment({
        ...project,
        TNYX_APP_VARIANT: 'preview',
        CI: 'false',
      }),
      encoding: 'utf8',
      timeout: 30_000,
    },
  ),
);
requirePreviewConfig(config, project);
await requireHostedProject(project, process.env.EXPO_TOKEN);
requireCurrentMain();
const env = cleanEnvironment({
  ...project,
  TNYX_APP_VARIANT: 'preview',
  EXPO_TOKEN: process.env.EXPO_TOKEN,
});
const cli = resolve(root, '.github/preview-eas-cli/node_modules/.bin/eas');
const args = [
  'build',
  '--platform',
  'android',
  '--profile',
  'preview',
  '--non-interactive',
  '--no-wait',
];
run(cli, args, { cwd: mobile, env, timeout: 1_200_000 });
