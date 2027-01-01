import type { StepContent } from '../onboarding.types';
import { passwordMin, passwordMax } from '../validation';

export function passwordStep(
  value: string,
  visible: boolean,
  onToggle: () => void,
  error?: string,
): StepContent {
  return {
    description: `Use ${passwordMin}–${passwordMax} characters.`,
    field: {
      passwordVisibility: { visible, onToggle },
      accessibilityLabel: 'Password',
      placeholder: 'Password',
      keyboardType: 'default',
      returnKeyType: 'next',
      value,
      error,
    },
  };
}
