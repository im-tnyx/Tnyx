import { minMm, maxMm, minKg, maxKg } from '../../core/measurements';
import { changeBirthDate, sampleDate, type BirthDate } from './birthDate';
import { buildFlow, profileProvides, type SampleProfile } from './flowEngine';
import type { SetupId, SetupStep } from './stepRegistry';
import {
  activityChoices,
  goals,
  sexChoices,
  type ActivityLevel,
  type Goal,
  type SexChoice,
} from './setupChoices';
import type { UnitDraft } from './units';
import {
  validateFullName,
  validateMobileNumber,
  validateUsername,
} from './validation';

const sampleHeightMm = 1700;
const sampleWeightKg = 75;

// Contact and auth editors are intentionally outside the resumable setup answers.
export type SetupDraft = {
  username: string;
  fullName: string;
  birthDate: BirthDate | null;
  sex: SexChoice | null;
  units: UnitDraft;
  heightMm: number;
  weightKg: number;
  activityLevel: ActivityLevel | null;
  goal: Goal | null;
};

export type Checkpoint = {
  profile: SampleProfile;
  furthest: SetupId;
  draft: SetupDraft;
};

export type PreviewStart = 'email' | 'loginEmail' | 'setupProgress' | SetupId;

export type PreviewSession = Omit<Checkpoint, 'furthest'> & {
  start: PreviewStart;
  furthest: SetupId | undefined;
};

// Supply sample values only for questions already answered in this scenario.
export function startPreview(
  profile: SampleProfile,
  entry: PreviewStart | 'guest',
): PreviewSession {
  const guest = entry === 'guest';
  const { steps, showCelebration } = buildFlow(
    guest ? 'guest' : 'registered',
    profile,
  );
  const start = entry === 'guest' ? steps[0]?.id : entry;
  if (!start || (start === 'setupProgress' && !showCelebration))
    throw new Error('Choose a visible setup step.');
  const auth = start === 'email' || start === 'loginEmail';
  const first = auth
    ? steps[0]?.id
    : start === 'setupProgress'
      ? steps.at(-1)?.id
      : start;
  const index = steps.findIndex(({ id }) => id === first);
  if (!auth && index < 0) throw new Error('Choose a visible setup step.');
  const earlier = steps.slice(
    0,
    start === 'setupProgress' ? steps.length : Math.max(index, 0),
  );
  const provided = (id: SetupId) =>
    !guest &&
    (profileProvides(profile, id) || earlier.some((step) => step.id === id));
  return {
    profile,
    start,
    furthest: first,
    draft: {
      username: provided('username') ? 'alex_29' : '',
      fullName: provided('fullName') ? 'Alex Morgan' : '',
      birthDate: provided('dateOfBirth') ? sampleDate : null,
      sex: provided('sex') ? 'Male' : null,
      units: { system: 'Metric', custom: null },
      heightMm: sampleHeightMm,
      weightKg: sampleWeightKg,
      activityLevel: provided('activityLevel') ? 'Active' : null,
      goal: provided('goal') ? 'Maintain' : null,
    },
  };
}

export function validDate(date: BirthDate, today: BirthDate) {
  if (![date.year, date.month, date.day].every(Number.isInteger)) return false;
  const bounded = changeBirthDate(date, 'day', date.day, today);
  return (
    bounded.year === date.year &&
    bounded.month === date.month &&
    bounded.day === date.day
  );
}

export function validHeight(mm: number) {
  return Number.isInteger(mm) && mm >= minMm && mm <= maxMm;
}

export function validWeight(kg: number) {
  return Number.isFinite(kg) && kg >= minKg && kg <= maxKg;
}

export function setupValidation(
  draft: SetupDraft,
  mobileNumber: string,
  today: BirthDate,
  touched: boolean,
  goalOptional = false,
) {
  const username = validateUsername(draft.username, touched);
  const fullName = validateFullName(draft.fullName, touched);
  const mobile = validateMobileNumber(mobileNumber, touched);
  const valid: Record<SetupId, boolean> = {
    username: username.valid,
    fullName: fullName.valid,
    dateOfBirth: draft.birthDate !== null && validDate(draft.birthDate, today),
    sex: sexChoices.some(({ label }) => label === draft.sex),
    mobileNumber: mobile.valid,
    units: draft.units.system !== 'Custom' || draft.units.custom !== null,
    height: validHeight(draft.heightMm),
    currentWeight: validWeight(draft.weightKg),
    activityLevel: activityChoices.some(
      ({ label }) => label === draft.activityLevel,
    ),
    goal:
      (goalOptional && draft.goal === null) ||
      goals.some(({ label }) => label === draft.goal),
  };
  return { valid, username, fullName, mobile };
}

export function furthestVisited(
  steps: readonly SetupStep[],
  saved: SetupId | undefined,
  next: SetupId,
) {
  const position = (id: SetupId) => steps.findIndex((step) => step.id === id);
  return !saved || position(next) > position(saved) ? next : saved;
}

// Editing an earlier answer keeps the furthest visit. An unfinished edit needs
// to be corrected first. Defaults alone never advance past a screen we visited.
export function resumeStep(
  { profile, furthest, draft }: Checkpoint,
  today: BirthDate,
) {
  const { steps, goalOptional } = buildFlow('registered', profile);
  const { valid } = setupValidation(draft, '', today, true, goalOptional);
  if (!steps.some(({ id }) => id === furthest)) return steps[0];
  return steps.find(({ id }) => id === furthest || !valid[id]);
}
