import type { StepContent } from '../onboarding.types';

export function fullNameStep(value: string, error?: string): StepContent {
  return {
    description: '',
    field: {
      accessibilityLabel: 'Full name',
      leadingIcon: 'person',
      placeholder: 'Full name',
      autoCapitalize: 'words',
      keyboardType: 'default',
      returnKeyType: 'next',
      value,
      error,
    },
  };
}
