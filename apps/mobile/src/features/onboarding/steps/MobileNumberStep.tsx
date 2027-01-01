import type { ComponentProps } from 'react';
import { View } from 'react-native';
import { foundation, useTheme } from '../../../core/theme';
import { AppText, TextField } from '../../../core/ui';
import type { StepContent } from '../onboarding.types';

export function mobileNumberStep(value: string, error?: string): StepContent {
  return {
    description: 'Use a sample mobile number.',
    field: {
      accessibilityLabel: 'Mobile number, optional, India +91, 10 digits',
      placeholder: '10 digits',
      keyboardType: 'number-pad',
      returnKeyType: 'done',
      value,
      error,
    },
  };
}

export function MobileNumberField(props: ComponentProps<typeof TextField>) {
  const { colors } = useTheme();
  return (
    <View style={{ flexDirection: 'row', gap: foundation.space.inset }}>
      <View
        accessibilityElementsHidden
        importantForAccessibility="no-hide-descendants"
        style={{
          flexDirection: 'row',
          alignItems: 'center',
          alignSelf: 'flex-start',
          minHeight: foundation.controlMin,
          gap: foundation.space.inset,
        }}
      >
        <AppText variant="header">🇮🇳 +91</AppText>
        <View
          style={{
            width: 1,
            height: foundation.iconSize.medium,
            backgroundColor: colors.progressTrack,
          }}
        />
      </View>
      <View style={{ flex: 1 }}>
        <TextField {...props} />
      </View>
    </View>
  );
}
