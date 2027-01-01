import { View } from 'react-native';
import { useTheme } from '../../theme';
import { AppText } from '../typography/AppText';

// The sibling native input owns editing, paste, focus and accessibility.
export function OtpSlots({
  value,
  length,
  focused,
}: {
  value: string;
  length: number;
  focused: boolean;
}) {
  const {
    colors,
    components: { field },
  } = useTheme();
  const { code } = field;
  return (
    <View
      pointerEvents="none"
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      style={{
        flexDirection: 'row',
        direction: 'ltr',
        gap: code.gap,
        // Cover composing text that Android can draw even with transparent ink.
        backgroundColor: colors.surface,
      }}
    >
      {Array.from({ length }, (_, index) => {
        const active = focused && index === Math.min(value.length, length - 1);
        return (
          <View
            key={index}
            style={{
              flex: 1,
              minHeight: code.minHeight,
              justifyContent: 'center',
              backgroundColor: active ? colors.surface : code.background,
              borderRadius: code.radius,
              borderWidth: active ? code.activeOutline : code.outline,
              borderColor: active ? field.focus : field.border,
            }}
          >
            <AppText
              variant="header"
              numberOfLines={1}
              adjustsFontSizeToFit
              style={{ textAlign: 'center', fontVariant: ['tabular-nums'] }}
            >
              {value[index] ?? ' '}
            </AppText>
          </View>
        );
      })}
    </View>
  );
}
