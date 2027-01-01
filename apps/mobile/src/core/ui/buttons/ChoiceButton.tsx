import { useState } from 'react';
import { ActivityIndicator, Pressable } from 'react-native';
import { useTheme } from '../../theme/ThemeProvider';
import { foundation } from '../../theme/tokens/foundation';
import { AppText } from '../typography/AppText';
import type { ActionProps } from './Button';

// Selection is persistent state. Action emphasis is independent of that state.
export function ChoiceButton({
  title,
  onPress,
  selected,
  disabled = false,
  loading = false,
  accessibilityHint,
}: ActionProps & { selected: boolean }) {
  const t = useTheme();
  const foreground =
    selected === false ? t.colors.textPrimary : t.components.button.foreground;
  const blocked = disabled || loading;
  const [focused, setFocused] = useState(false);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={title}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: blocked, busy: loading, selected }}
      disabled={blocked}
      onPress={onPress}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      style={({ pressed }) => {
        const activePress = pressed && !blocked;
        const restingBorderWidth = focused ? 3 : selected ? 2 : 1;
        const borderWidth = activePress
          ? focused
            ? 5
            : 4
          : restingBorderWidth;
        return {
          minHeight: t.components.button.minHeight,
          justifyContent: 'center',
          // Grow the inward border without moving the label or resizing on press.
          padding: foundation.space.medium - (borderWidth - restingBorderWidth),
          borderRadius: t.components.button.radius,
          borderWidth,
          borderColor: activePress
            ? foreground
            : focused
              ? selected === false
                ? t.colors.focusRing
                : foreground
              : t.colors.surfaceBorder,
          backgroundColor:
            selected === false
              ? t.colors.surface
              : t.components.button.background,
          opacity: blocked ? 0.55 : 1,
        };
      }}
    >
      {loading ? (
        <ActivityIndicator color={foreground} />
      ) : (
        <AppText variant="label" style={{ color: foreground }}>
          {title}
        </AppText>
      )}
    </Pressable>
  );
}
