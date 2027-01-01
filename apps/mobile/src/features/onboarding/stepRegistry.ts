// A screen has a stable identity even if its position changes between runs.
export const stepRegistry = {
  username: {
    group: 'account',
    keyboard: true,
    label: 'Username',
    title: 'Choose your username',
    notice: 'Preview only. Availability not checked.',
  },
  fullName: {
    group: 'account',
    keyboard: true,
    label: 'Full name',
    title: "What's your full name?",
    notice: 'Preview only. Use a sample name.',
  },
  dateOfBirth: {
    group: 'account',
    keyboard: false,
    label: 'Date of birth',
    title: 'When were you born?',
    notice: 'Preview only. Use a sample date.',
  },
  sex: {
    group: 'account',
    keyboard: false,
    label: 'Sex',
    title: "What's your sex?",
    notice: 'Preview only. Nothing will be saved.',
  },
  mobileNumber: {
    group: 'account',
    keyboard: true,
    label: 'Mobile number',
    title: "What's your number?",
    notice: 'Optional. No SMS will be sent.',
  },
  units: {
    group: 'fitness',
    keyboard: false,
    label: 'Units',
    title: 'Choose your units',
    notice: 'Preview only. No data saved.',
  },
  height: {
    group: 'fitness',
    keyboard: false,
    label: 'Height',
    title: 'How tall are you?',
    notice: 'Preview only. Use a sample height.',
  },
  currentWeight: {
    group: 'fitness',
    keyboard: false,
    label: 'Current weight',
    title: "What's your weight?",
    notice: 'Preview only. Sample weight.',
  },
  activityLevel: {
    group: 'fitness',
    keyboard: false,
    label: 'Activity level',
    title: 'How active are you?',
    notice: 'Preview only. Nothing will be saved.',
  },
  goal: {
    group: 'fitness',
    keyboard: false,
    label: 'Goal',
    title: "What's your goal?",
    notice: 'Preview only. Nothing will be saved.',
  },
} as const;

export type SetupId = keyof typeof stepRegistry;
export type FitnessId = {
  [K in SetupId]: (typeof stepRegistry)[K]['group'] extends 'fitness'
    ? K
    : never;
}[SetupId];

export function isSetupStep(id: unknown): id is SetupId {
  return typeof id === 'string' && Object.hasOwn(stepRegistry, id);
}

export function setupStep(id: SetupId) {
  return { id, ...stepRegistry[id] };
}

export type SetupStep = ReturnType<typeof setupStep>;
