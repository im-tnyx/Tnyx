import type { FitnessId, SetupId } from './stepRegistry';

export type FlowKind = 'registered' | 'guest';

type FlowConfig = {
  readonly steps: readonly SetupId[];
  readonly allowSkip: boolean;
  readonly showProgress: boolean;
  readonly showProfilePreview: boolean;
  readonly showCelebration: boolean;
  readonly goalOptional: boolean;
  readonly destination: '/home';
};

// Edit only the ordered screen IDs to shorten, extend or reorder a run.
// Authentication and the optional summary are outside the question count.
export const onboardingConfig: {
  readonly registered: FlowConfig & { readonly allowSkip: false };
  readonly guest: FlowConfig & { readonly steps: readonly FitnessId[] };
} = {
  registered: {
    steps: [
      'username',
      'fullName',
      'dateOfBirth',
      'sex',
      'mobileNumber',
      'units',
      'height',
      'currentWeight',
      'activityLevel',
      'goal',
    ],
    allowSkip: false,
    showProgress: true,
    showProfilePreview: true,
    showCelebration: true,
    goalOptional: false,
    destination: '/home',
  },
  guest: {
    steps: ['units', 'goal'],
    allowSkip: true,
    showProgress: true,
    showProfilePreview: false,
    showCelebration: false,
    goalOptional: true,
    destination: '/home',
  },
};
