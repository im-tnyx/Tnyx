// Trusted-main iOS admission. Application source is data; no package hooks run here.
import { appendFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { selectQaSource } from './select-qa-source.mjs';
import { capture, requireCurrentMain, repository } from '../mobile/common.mjs';

export function admitIos(env, api) {
  if (
    env.QA_IOS_SIGN === 'true' &&
    (env.QA_IOS_TARGET !== 'device' || env.QA_SOURCE !== 'main')
  ) {
    throw new Error('Apple signing requires main device target');
  }
  if (!['simulator', 'device'].includes(env.QA_IOS_TARGET)) {
    throw new Error('Explicit iOS simulator or device target required');
  }
  const selected = selectQaSource(env, api, { platform: 'ios' });
  if (env.QA_IOS_TARGET === 'device') {
    if (selected.source !== 'main' || selected.signing !== 'persistent-test') {
      throw new Error('Device signing input requires main and persistent-test');
    }
  } else if (selected.signing !== 'ephemeral') {
    throw new Error(
      'Simulator build is credential-free and cannot be signed for a device',
    );
  }
  return {
    ...selected,
    platform: 'ios',
    target: env.QA_IOS_TARGET,
    runId: env.GITHUB_RUN_ID,
    runAttempt: 1,
    trustedWorkflowRevision: env.GITHUB_SHA,
  };
}

if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  try {
    requireCurrentMain();
    const api = (endpoint) =>
      JSON.parse(capture('gh', ['api', `repos/${repository}/${endpoint}`]));
    const selected = admitIos(process.env, api);
    const run = api(`actions/runs/${selected.runId}`);
    if (
      run.repository?.id !== 1496080772 ||
      run.head_sha !== selected.base ||
      run.head_branch !== 'main' ||
      run.event !== 'workflow_dispatch' ||
      run.run_attempt !== 1 ||
      String(run.id) !== selected.runId ||
      run.actor?.id !== 271889561 ||
      run.triggering_actor?.id !== 271889561 ||
      run.path !== '.github/workflows/mobile-qa-build.yml'
    ) {
      throw new Error('Current iOS run identity mismatch');
    }
    if (process.env.GITHUB_OUTPUT)
      appendFileSync(
        process.env.GITHUB_OUTPUT,
        `head=${selected.head}\nsource=${selected.source}\ntarget=${selected.target}\nadmission=${JSON.stringify(selected)}\n`,
      );
    console.log(JSON.stringify(selected));
  } catch {
    console.error('iOS admission failed');
    process.exitCode = 1;
  }
}
