import { Platform } from 'react-native';
import type { StepContent } from '../onboarding.types';
import { codeLength } from '../validation';

export function otpStep(email: string, code: string): StepContent {
  return {
    description: email.trim(),
    field: {
      accessibilityLabel: 'Six-digit verification code',
      value: code,
      codeLength,
      keyboardType: 'number-pad',
      // On iOS a non-default return key adds a toolbar to the number pad.
      // Both code flows already have Continue in the permanent sheet.
      returnKeyType: Platform.OS === 'ios' ? 'default' : 'next',
    },
  };
}
