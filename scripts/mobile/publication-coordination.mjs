import { execFileSync } from 'node:child_process';

// Authenticated CLI failures can embed stderr or response bodies in the error.
// Report only the fixed operation name. Never expose the captured payload.
export function readEasJson(eas, args, env, cwd, execute = execFileSync) {
  const command = args[0];
  if (!['branch:list', 'channel:list', 'update:view'].includes(command))
    throw Error('Unsupported EAS read operation.');
  try {
    return JSON.parse(
      execute(eas, args, {
        cwd,
        env,
        encoding: 'utf8',
        timeout: 60_000,
        maxBuffer: 8 * 1024 * 1024,
        stdio: ['ignore', 'pipe', 'pipe'],
      }),
    );
  } catch {
    throw Error('Unable to verify EAS ' + command + ' response.');
  }
}

export function readEasPages(
  eas,
  command,
  limit,
  extract,
  env,
  cwd,
  execute = execFileSync,
) {
  const result = [],
    seen = new Set();
  if (!Number.isSafeInteger(limit) || limit < 1 || limit > 50)
    throw Error('Invalid inventory page size.');
  for (let offset = 0; offset < 10_000; offset += limit) {
    const raw = readEasJson(
      eas,
      [
        command,
        '--json',
        '--non-interactive',
        '--limit',
        String(limit),
        '--offset',
        String(offset),
      ],
      env,
      cwd,
      execute,
    );
    const page = extract(raw);
    if (!Array.isArray(page) || page.length > limit)
      throw Error('Invalid EAS inventory page.');
    const fingerprint = JSON.stringify(page);
    if (page.length && seen.has(fingerprint))
      throw Error('Repeated EAS inventory page.');
    seen.add(fingerprint);
    result.push(...page);
    if (page.length < limit) return result;
  }
  throw Error('EAS pagination exceeded bounded isolation check.');
}

// An actual write must return fresh service identities. Check all visible recent
// records. The bounded response is not a complete history of the project.
export function requireNewUpdateGroup(before, rows) {
  const ids = new Set(rows.map((u) => u.id.toLowerCase()));
  const group = rows[0].group.toLowerCase();
  if (
    before.some((branch) =>
      branch.updates.some(
        (u) =>
          ids.has(String(u?.id).toLowerCase()) ||
          String(u?.group).toLowerCase() === group,
      ),
    )
  )
    throw Error('Publication reused an existing group or update identity.');
}

const cardBranch =
  /^expo-go-preview(?:-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})?$/;

export function requireModeBranchInventory(branches, mode) {
  if (
    !['shared', 'dedicated', 'disabled'].includes(mode) ||
    !Array.isArray(branches)
  )
    throw new Error('Invalid delivery mode or branch inventory.');
  if (
    branches.some(
      (branch) =>
        !cardBranch.test(branch?.name ?? '') &&
        branch?.name !== 'tnyx-preview' &&
        !/^pr-draft-[1-9][0-9]*$/.test(branch?.name ?? ''),
    )
  )
    throw new Error('Unknown Expo branch destination.');
}

// The only supported channel in a preview project is the Ready channel.
// Before it is provisioned, Main and Draft can still publish without a channel.
export function requirePreviewChannels(
  branches,
  channels,
  readyRequired = false,
) {
  if (!Array.isArray(channels)) throw Error('Invalid channel inventory.');
  if (!channels.length && !readyRequired) return;
  const ready = branches.filter((b) => b.name === 'tnyx-preview');
  if (
    channels.length !== 1 ||
    ready.length !== 1 ||
    !ready[0].id ||
    typeof ready[0].id !== 'string'
  ) {
    throw Error('Expected exactly one Ready channel and branch.');
  }
  const [channel] = channels;
  if (
    channel?.name !== ready[0].name ||
    (channel.isPaused !== undefined && channel.isPaused !== false)
  ) {
    throw Error('Unexpected or paused preview channel.');
  }
  let mapping;
  try {
    if (typeof channel.branchMapping !== 'string') throw Error();
    mapping = JSON.parse(channel.branchMapping);
  } catch {
    throw Error('Cannot parse Ready channel mapping.');
  }
  const linked = channel.updateBranches;
  if (
    mapping?.version !== 0 ||
    !Array.isArray(mapping.data) ||
    mapping.data.length !== 1 ||
    mapping.data[0]?.branchId !== ready[0].id ||
    mapping.data[0].branchMappingLogic !== 'true' ||
    !Array.isArray(linked) ||
    linked.length !== 1 ||
    linked[0]?.name !== ready[0].name ||
    linked[0]?.id !== ready[0].id
  ) {
    throw Error(
      'Ready channel must map unconditionally and exclusively to the preview branch.',
    );
  }
  return ready[0].id;
}

// A publish may introduce its target. Every prior branch must keep its ID.
export function requireStableBranches(before, after, destination) {
  const current = new Map(after.map(({ name, id }) => [name, id]));
  const expectedCount =
    before.length + Number(!before.some((b) => b.name === destination));
  if (
    !current.has(destination) ||
    current.size !== expectedCount ||
    before.some((b) => current.get(b.name) !== b.id)
  )
    throw Error('Expo branch inventory changed during publication.');
}

export function requireManualCardCompatibility(
  branches,
  dedicatedCardVerified = false,
) {
  if (
    !Array.isArray(branches) ||
    branches.some((branch) => typeof branch?.name !== 'string')
  ) {
    throw new Error(
      'Cannot verify Expo branch inventory before manual publication.',
    );
  }
  if (new Set(branches.map((branch) => branch.name)).size !== branches.length) {
    throw new Error('Ambiguous Expo branch inventory.');
  }
  if (
    !dedicatedCardVerified &&
    branches.some((branch) => cardBranch.test(branch.name))
  ) {
    throw new Error(
      'Manual OTA is blocked while an Expo Go Projects card branch exists: branch-order compatibility is unverified.',
    );
  }
  if (
    branches.some(
      (branch) =>
        !(dedicatedCardVerified && cardBranch.test(branch.name)) &&
        branch.name !== 'tnyx-preview' &&
        !/^pr-draft-[1-9][0-9]*$/.test(branch.name),
    )
  ) {
    throw new Error(
      'Unknown Expo branch may own the Projects card or production destination.',
    );
  }
}

export function requireCardChannelIsolation(channels, branch, branchId) {
  if (!cardBranch.test(branch) || !Array.isArray(channels)) {
    throw new Error(
      'Cannot verify main-card destination or channel inventory.',
    );
  }
  const seen = new Set();
  for (const channel of channels) {
    if (typeof channel?.name !== 'string' || seen.has(channel.name)) {
      throw new Error('Ambiguous Expo channel inventory.');
    }
    seen.add(channel.name);
    let mapping;
    try {
      mapping = JSON.parse(channel.branchMapping);
    } catch {
      throw new Error('Cannot parse Expo channel mapping.');
    }
    if (
      mapping?.version !== 0 ||
      !Array.isArray(mapping.data) ||
      mapping.data.some((item) => typeof item?.branchId !== 'string') ||
      !Array.isArray(channel.updateBranches)
    ) {
      throw new Error('Unsupported Expo channel mapping.');
    }
    if (
      channel.name === branch ||
      mapping.data.some((item) => item.branchId === branchId) ||
      channel.updateBranches.some(
        (item) => item?.name === branch || (branchId && item?.id === branchId),
      )
    ) {
      throw new Error('Main-card branch is mapped to an Expo channel.');
    }
  }
}
