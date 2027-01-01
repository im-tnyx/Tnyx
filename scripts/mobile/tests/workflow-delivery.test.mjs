import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { admittedDelivery } from '../expo-identity.mjs';
import { inspectMainProvenance } from '../main-card.mjs';

const primary = {
  EXPO_OWNER: 'fixture',
  EXPO_SLUG: 'app',
  EAS_PROJECT_ID: '11111111-1111-4111-8111-111111111111',
};
const separate = {
  EXPO_CARD_SLUG: 'card',
  EAS_CARD_PROJECT_ID: '22222222-2222-4222-8222-222222222222',
};
const same = {
  EXPO_CARD_SLUG: primary.EXPO_SLUG,
  EAS_CARD_PROJECT_ID: primary.EAS_PROJECT_ID,
};
function cli(file, args, env) {
  return spawnSync(
    process.execPath,
    ['scripts/mobile/' + file + '.mjs', ...args],
    {
      env: {
        PATH: process.env.PATH,
        SystemRoot: process.env.SystemRoot,
        ...env,
      },
      encoding: 'utf8',
    },
  );
}
for (const [name, mode, pair, expected, selected] of [
  ['explicit Shared', 'shared', {}, 'shared', same],
  ['matching Shared', 'shared', same, 'shared', same],
  ['distinct Dedicated', 'dedicated', separate, 'dedicated', separate],
  ['Disabled', 'disabled', {}, 'disabled', {}],
  ['legacy Dedicated', '', separate, 'dedicated', separate],
  ['legacy Disabled', '', {}, 'disabled', {}],
]) {
  test('identity CLIs emit trusted outputs for ' + name, () => {
    const dir = mkdtempSync(join(tmpdir(), 'delivery-'));
    try {
      for (const cmd of ['emit-card', 'emit-preview']) {
        const file = join(dir, cmd);
        const r = cli('expo-identity', [cmd], {
          ...primary,
          ...pair,
          EXPO_MAIN_CARD_MODE: mode,
          GITHUB_OUTPUT: file,
        });
        assert.equal(r.status, 0, r.stderr);
        const out = Object.fromEntries(
          readFileSync(file, 'utf8')
            .trimEnd()
            .split('\n')
            .map((l) => l.split('=')),
        );
        assert.deepEqual(out, {
          owner: primary.EXPO_OWNER,
          slug: primary.EXPO_SLUG,
          project_id: primary.EAS_PROJECT_ID,
          mode: expected,
          card_slug: selected.EXPO_CARD_SLUG ?? '',
          card_project: selected.EAS_CARD_PROJECT_ID ?? '',
        });
        const env = {
          EXPO_OWNER: out.owner,
          EXPO_SLUG: out.slug,
          EAS_PROJECT_ID: out.project_id,
          EXPO_MAIN_CARD_MODE: out.mode,
          EXPO_CARD_SLUG: out.card_slug,
          EAS_CARD_PROJECT_ID: out.card_project,
        };
        assert.equal(admittedDelivery(env).mode, expected);
        if (expected === 'disabled' && cmd === 'emit-card') {
          const result = cli('main-card', ['publish', 'absent-artifact'], env);
          assert.equal(result.status, 0, result.stderr);
          assert.match(result.stdout, /disabled/i);
        }
      }
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });
}
test('publisher CLIs reject missing or inconsistent admission before execution', () => {
  for (const [script, args] of [
    ['main-card', ['publish', 'fixture']],
    ['draft-preview', ['publish', 'publish_update']],
  ]) {
    for (const env of [
      {},
      { EXPO_MAIN_CARD_MODE: 'shared' },
      { EXPO_MAIN_CARD_MODE: 'other', ...same },
      { EXPO_MAIN_CARD_MODE: 'shared', ...separate },
      { EXPO_MAIN_CARD_MODE: 'dedicated', ...same },
      { EXPO_MAIN_CARD_MODE: 'disabled', ...separate },
    ]) {
      const r = cli(script, args, { ...primary, ...env });
      assert.equal(r.status, 1);
      assert.match(r.stderr, /admitted|mode|identity|destination/i);
    }
  }
});
test('workflow publisher checkouts bind trusted SHA, full history and admitted destinations', () => {
  for (const [file, job, publisher] of [
    ['mobile', 'check', 'publish_main_card'],
    ['eas-preview', 'admit', 'preview'],
  ]) {
    const yaml = readFileSync(
      new URL('../../../.github/workflows/' + file + '.yml', import.meta.url),
      'utf8',
    ).replaceAll('\r\n', '\n');
    const protectedJob = yaml.split('\n  ' + publisher + ':\n')[1];
    assert(
      protectedJob.includes(
        'ref: ${{ github.sha }}\n          fetch-depth: 0\n          persist-credentials: false',
      ),
    );
    assert.equal(protectedJob.split('fetch-depth: 0').length, 2);
    for (const [key, output, step] of [
      ['EXPO_MAIN_CARD_MODE', 'mode', 'mode'],
      ['EXPO_SLUG', 'expo_slug', 'slug'],
      ['EXPO_OWNER', 'expo_owner', 'owner'],
      ['EAS_PROJECT_ID', 'project_id', 'project_id'],
      ['EXPO_CARD_SLUG', 'card_slug', 'card_slug'],
      ['EAS_CARD_PROJECT_ID', 'card_project', 'card_project'],
    ]) {
      assert(
        yaml.includes(output + ': ${{ steps.identity.outputs.' + step + ' }}'),
      );
      if (job === 'check')
        assert(
          yaml.includes(key + ': ${{ steps.identity.outputs.' + step + ' }}'),
        );
      assert(
        protectedJob.includes(
          key + ': ${{ needs.' + job + '.outputs.' + output + ' }}',
        ),
      );
    }
    if (job === 'check') {
      assert(
        protectedJob.includes(
          "(needs.check.outputs.mode == 'shared' || needs.check.outputs.mode == 'dedicated') && needs.check.outputs.card_project != '' && needs.check.outputs.card_slug != ''",
        ),
      );
      assert.equal(
        yaml.split(
          "(steps.identity.outputs.mode == 'shared' || steps.identity.outputs.mode == 'dedicated') && steps.identity.outputs.card_project != '' && steps.identity.outputs.card_slug != ''",
        ).length - 1,
        2,
      );
      assert(yaml.includes("if: steps.identity.outputs.card_project == ''"));
      assert(
        protectedJob.includes('node scripts/mobile/main-card.mjs publish'),
      );
    } else {
      assert(protectedJob.includes('test "$APPROVED_HEAD" = "$EXPECTED_HEAD"'));
      assert(
        protectedJob.includes('node scripts/mobile/draft-preview.mjs publish'),
      );
      assert(protectedJob.includes('node scripts/mobile/eas.mjs'));
    }
  }
});
test('EAS workflow approval rejects a different reviewed SHA', () => {
  const yaml = readFileSync(
    new URL('../../../.github/workflows/eas-preview.yml', import.meta.url),
    'utf8',
  );
  const guard = yaml.match(
    /run: (test "\$APPROVED_HEAD" = "\$EXPECTED_HEAD")/,
  )[1];
  for (const [approved, exit] of [
    ['a'.repeat(40), 0],
    ['b'.repeat(40), 1],
  ]) {
    assert.equal(
      spawnSync('bash', ['-c', guard], {
        env: {
          PATH: process.env.PATH,
          APPROVED_HEAD: approved,
          EXPECTED_HEAD: 'a'.repeat(40),
        },
      }).status,
      exit,
    );
  }
});

test('Main provenance proves an older Git ancestor and rejects unavailable history', () => {
  const dir = mkdtempSync(join(tmpdir(), 'delivery-history-'));
  try {
    const git = (...args) =>
      execFileSync('git', ['-C', dir, ...args], {
        encoding: 'utf8',
        stdio: ['ignore', 'pipe', 'pipe'],
      }).trim();
    git('init', '-q');
    const commit = () => {
      git(
        '-c',
        'user.name=Fixture',
        '-c',
        'user.email=fixture@example.invalid',
        '-c',
        'commit.gpgsign=false',
        'commit',
        '-q',
        '--allow-empty',
        '-m',
        'fixture',
      );
      return git('rev-parse', 'HEAD');
    };
    const parent = commit(),
      head = commit(),
      branch = { name: 'expo-go-preview', id: primary.EAS_PROJECT_ID };
    const inspect = (sha) => {
      const updates = ['android', 'ios'].map((platform, i) => ({
        id: i ? separate.EAS_CARD_PROJECT_ID : primary.EAS_PROJECT_ID,
        platform,
        group: primary.EAS_PROJECT_ID,
        gitCommitHash: sha,
        isGitWorkingTreeDirty: false,
        runtime: { version: 'exposdk:58.0.0' },
        branch,
        actor: { id: 'fixture' },
      }));
      return inspectMainProvenance(
        { ...branch, updates },
        {
          head,
          runtimeVersion: 'exposdk:58.0.0',
          execute: (_cmd, args) => git(...args),
          read: () =>
            updates.map((u) => ({
              ...u,
              branch: branch.name,
              runtimeVersion: u.runtime.version,
            })),
        },
      );
    };
    assert.equal(inspect(parent).length, 2);
    assert.throws(
      () => inspect('f'.repeat(40)),
      /not a valid commit|not a valid object/i,
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
