// Expo Go's first-branch selection has no documented EAS ordering guarantee.
// Keep operations that could displace an existing Projects card fail closed.
const cardBranch =
  /^expo-go-preview(?:-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})?$/;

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
