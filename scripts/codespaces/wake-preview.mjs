import { setTimeout as wait } from 'node:timers/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { capture, repository, requireCurrentMain } from '../mobile/common.mjs';

export function validateCodespace(space, name, id) {
  if (
    !/^[a-z0-9][a-z0-9-]{2,100}$/.test(name ?? '') ||
    name === 'false' ||
    !/^[1-9][0-9]*$/.test(id ?? '') ||
    space.name !== name ||
    String(space.id) !== id ||
    space.repository?.id !== 1496080772 ||
    space.repository?.full_name !== repository ||
    space.owner?.login !== 'im-tnyx' ||
    space.owner?.id !== 271889561
  ) {
    throw new Error(
      'Set TANIX_PREVIEW_CODESPACE and TANIX_PREVIEW_CODESPACE_ID to a dedicated owner Tnyx Codespace',
    );
  }
}
// Only explicit Owner Live dispatches may wake the verified dedicated target.
export async function ensureDedicatedPreviewAvailable(
  name,
  id,
  api,
  pause = wait,
  attempts = 24,
) {
  if (
    typeof name !== 'string' ||
    !/^[a-z0-9][a-z0-9-]{2,100}$/.test(name) ||
    name === 'false' ||
    typeof id !== 'string' ||
    !/^[1-9][0-9]*$/.test(id) ||
    !Number.isSafeInteger(Number(id)) ||
    !Number.isInteger(attempts) ||
    attempts < 1 ||
    attempts > 120
  )
    throw new Error('WAKE_IDENTITY_DENIED');
  const path = `/user/codespaces/${name}`;
  const readState = async () => {
    const metadata = await api('GET', path);
    try {
      validateCodespace(metadata, name, id);
    } catch {
      throw new Error('WAKE_IDENTITY_DENIED');
    }
    return metadata.state;
  };
  const initial = await readState();
  if (initial === 'Available') return 'ALREADY_AVAILABLE';
  if (initial === 'Shutdown') await api('POST', `${path}/start`);
  else if (initial !== 'Starting') throw new Error('WAKE_STATE_UNSUPPORTED');
  for (let i = 0; i < attempts; i++) {
    const current = await readState();
    if (current === 'Available') return 'AVAILABLE';
    if (!['Starting', 'Shutdown'].includes(current))
      throw new Error('WAKE_STATE_CHANGED');
    if (i + 1 < attempts) await pause(5000);
  }
  throw new Error('WAKE_TIMEOUT');
}

async function wake() {
  throw new Error('WAKE_LEGACY_DISABLED_USE_PROTECTED_WORKFLOW');
}

if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  wake().catch((error) => {
    const code = /^WAKE_[A-Z_]+$/.test(error?.message ?? '')
      ? error.message
      : 'WAKE_FAILED';
    console.error(`::error::${code}`);
    process.exitCode = 1;
  });
}
