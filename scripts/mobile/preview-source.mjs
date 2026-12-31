import { appendFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { capture, repository, requireCurrentMain } from './common.mjs';
import { selectOtaPreview } from './draft-preview.mjs';
import { validatePR } from '../codespaces/pull-latest-pr.mjs';

export function selectPreviewSource(env, main, api) {
  const {
    OPERATION: op,
    PR_NUMBER: pr,
    EXPECTED_HEAD: head,
    PLATFORM: platform,
  } = env;
  if (
    !/^[a-f0-9]{40}$/.test(head ?? '') ||
    !['android', 'ios', 'all'].includes(platform)
  )
    throw Error('Expected reviewed SHA and supported platform required.');
  if (op === 'build_preview' && !pr) {
    if (head !== main) throw Error('Selected main revision moved.');
    return { head, base: main };
  }
  if (!/^[1-9][0-9]*$/.test(pr ?? '')) throw Error('Explicit PR required.');
  if (op === 'build_preview') {
    const selected = api('pulls/' + pr);
    if (validatePR(selected, pr) !== head || selected.base.sha !== main)
      throw Error('Selected PR revision or base changed.');
    // Keep native config, hooks, lockfile, build profile and scripts on trusted main.
    return selectOtaPreview(
      pr,
      selected.draft ? 'publish_draft_update' : 'publish_update',
      api,
      head,
      main,
      main,
    );
  }
  return selectOtaPreview(pr, op, api, head, main, main);
}
export function currentPreviewSource() {
  const main = requireCurrentMain();
  return selectPreviewSource(process.env, main, (path) =>
    JSON.parse(capture('gh', ['api', `repos/${repository}/${path}`])),
  );
}
if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  const { head, base } = currentPreviewSource();
  appendFileSync(process.env.GITHUB_OUTPUT, `head=${head}\nbase=${base}\n`);
}
