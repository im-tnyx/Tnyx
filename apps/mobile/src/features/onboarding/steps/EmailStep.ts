import type { StepContent } from '../onboarding.types';

export function emailStep(email: string, showError: boolean): StepContent {
  return {
    description: '',
    field: {
      accessibilityLabel: 'Email address',
      value: email,
      placeholder: 'you@example.com',
      keyboardType: 'email-address',
      returnKeyType: 'next',
      error: showError ? 'Enter a valid email address.' : undefined,
    },
  };
}
