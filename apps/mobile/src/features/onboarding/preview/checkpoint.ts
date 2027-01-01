import { localToday, type BirthDate } from '../birthDate';
import { profileProvides, type SampleProfile } from '../flowEngine';
import { isSetupStep } from '../stepRegistry';
import { activityChoices, goals, sexChoices } from '../setupChoices';
import {
  validDate,
  validHeight,
  validWeight,
  type Checkpoint,
} from '../setupDraft';
import type { UnitDraft } from '../units';

const maxLength = 8192;

function object(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function profileName(value: unknown): value is SampleProfile {
  return (
    value === 'New' ||
    value === 'Username' ||
    value === 'Mobile' ||
    value === 'Both' ||
    value === 'Ready'
  );
}

function sampleDate(value: unknown, today: BirthDate) {
  if (value === null) return null;
  if (object(value)) {
    const { year, month, day } = value;
    if (
      typeof year === 'number' &&
      typeof month === 'number' &&
      typeof day === 'number'
    ) {
      const date = { year, month, day };
      if (validDate(date, today)) return date;
    }
  }
}

function sampleUnits(value: unknown): UnitDraft | undefined {
  if (!object(value)) return;
  const { system, custom } = value;
  if (system !== 'Metric' && system !== 'Imperial' && system !== 'Custom')
    return;
  if (custom === null && system !== 'Custom') return { system, custom };
  if (!object(custom)) return;
  const { height, weight, distance } = custom;
  if (
    (height === 'cm' || height === 'ft/in') &&
    (weight === 'kg' || weight === 'lb') &&
    (distance === 'km' || distance === 'miles')
  ) {
    return { system, custom: { height, weight, distance } };
  }
}

function choice<T extends string>(
  value: unknown,
  options: readonly { label: T }[],
) {
  return value === null
    ? null
    : options.find(({ label }) => value === label)?.label;
}

// Rebuild the allowlist in both directions, down to nested unit and date fields.
// A partial text edit is legitimate. Resume checks its validity before advancing.
function selectCheckpoint(value: unknown, today: BirthDate): Checkpoint | null {
  if (!object(value) || !profileName(value.profile) || !object(value.draft))
    return null;
  const { profile, draft } = value;
  // A configured step may have moved or been removed since the last run.
  // Resume maps known IDs onto the current list. Auth and forged IDs stay invalid.
  const furthest = value.furthest;
  const { username, fullName, heightMm, weightKg } = draft;
  const birthDate = sampleDate(draft.birthDate, today);
  const units = sampleUnits(draft.units);
  const sex = choice(draft.sex, sexChoices);
  const activityLevel = choice(draft.activityLevel, activityChoices);
  const goal = choice(draft.goal, goals);
  if (
    !isSetupStep(furthest) ||
    profileProvides(profile, furthest) ||
    typeof username !== 'string' ||
    typeof fullName !== 'string' ||
    typeof heightMm !== 'number' ||
    !validHeight(heightMm) ||
    typeof weightKg !== 'number' ||
    !validWeight(weightKg) ||
    birthDate === undefined ||
    !units ||
    sex === undefined ||
    activityLevel === undefined ||
    goal === undefined
  )
    return null;
  return {
    profile,
    furthest,
    draft: {
      username,
      fullName,
      birthDate,
      sex,
      units,
      heightMm,
      weightKg,
      activityLevel,
      goal,
    },
  };
}

export function encodeCheckpoint(point: Checkpoint) {
  const safe = selectCheckpoint(point, localToday());
  if (!safe) throw new Error('Invalid preview draft.');
  const raw = JSON.stringify({ version: 1, ...safe });
  if (raw.length > maxLength) throw new Error('Preview draft too large.');
  return raw;
}

export function decodeCheckpoint(raw: string, today = localToday()) {
  if (raw.length > maxLength) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    return object(parsed) && parsed.version === 1
      ? selectCheckpoint(parsed, today)
      : null;
  } catch {
    return null;
  }
}
