import type { StepContent } from '../onboarding.types';
import { usernameMin, usernameMax } from '../validation';

export function usernameStep(value: string, error?: string): StepContent {
  return {
    description: `${usernameMin}–${usernameMax} characters. Start with a letter.`,
    field: {
      accessibilityLabel: 'Username',
      leadingIcon: 'alternate_email',
      placeholder: 'your_name',
      keyboardType: 'default',
      returnKeyType: 'next',
      value,
      error,
    },
  };
}
