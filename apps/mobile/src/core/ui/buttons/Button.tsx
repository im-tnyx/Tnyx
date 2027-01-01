import { useState } from 'react';
import { ActivityIndicator, Pressable, View } from 'react-native';
import { useTheme } from '../../theme/ThemeProvider';
import { foundation } from '../../theme/tokens/foundation';
import { Icon } from '../icons/Icon';
import type { IconName } from '../icons/iconRegistry';
import { AppText } from '../typography/AppText';

export type ActionProps = {
  title: string;
  onPress: () => void;
  accessibilityHint?: string;
  disabled?: boolean;
  loading?: boolean;
};

type ButtonProps = ActionProps &
  (
    | {
        variant?: 'primary' | 'secondary';
        expand?: boolean;
        placement?: never;
        icon?: never;
        trailingIcon?: never;
      }
    | {
        variant: 'quiet';
        placement?: 'center' | 'top' | 'inline';
        icon?: never;
        trailingIcon?: IconName;
        expand?: never;
      }
    | {
        variant: 'quiet';
        placement?: never;
        icon: IconName;
        trailingIcon?: never;
        expand?: never;
      }
  );

export function Button({
  title,
  onPress,
  variant = 'primary',
  expand = false,
  placement = 'center',
  icon,
  trailingIcon,
  accessibilityHint,
  disabled = false,
  loading = false,
}: ButtonProps) {
  const {
    components: { action },
  } = useTheme();
  const colors = action[variant];
  const quiet = variant === 'quiet';
  const inline = placement === 'inline';
  const [focused, setFocused] = useState(false);
  const blocked = disabled || loading;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={title}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: blocked, busy: loading }}
      disabled={blocked}
      onPress={onPress}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      hitSlop={
        inline
          ? { top: foundation.space.small, bottom: foundation.space.large }
          : undefined
      }
      style={({ pressed }) => ({
        minHeight: inline ? undefined : foundation.controlMin,
        minWidth: foundation.controlMin,
        maxWidth: '100%',
        width: expand ? '100%' : undefined,
        justifyContent: placement === 'top' ? 'flex-start' : 'center',
        opacity: disabled
          ? action.disabledOpacity
          : pressed && !blocked
            ? action.pressedOpacity
            : 1,
      })}
    >
      <View
        style={{
          minHeight: icon
            ? foundation.controlMin
            : quiet
              ? undefined
              : action.visibleMinHeight,
          flexDirection: trailingIcon ? 'row' : 'column',
          alignItems: icon || trailingIcon ? 'center' : undefined,
          gap: trailingIcon ? foundation.space.small : undefined,
          justifyContent: 'center',
          paddingHorizontal: quiet ? 0 : foundation.space.medium,
          paddingVertical: quiet ? 0 : foundation.space.small,
          borderRadius: quiet ? foundation.radius.control : action.radius,
          borderWidth: quiet ? 0 : foundation.stroke.control,
          borderColor: focused ? colors.focus : colors.border,
          backgroundColor: colors.background,
        }}
      >
        {loading ? (
          <ActivityIndicator color={colors.foreground} />
        ) : icon ? (
          <Icon name={icon} />
        ) : (
          <>
            <AppText
              variant="label"
              style={{
                color: colors.foreground,
                textAlign: 'center',
                flexShrink: trailingIcon ? 1 : undefined,
              }}
            >
              {title}
            </AppText>
            {trailingIcon && <Icon name={trailingIcon} size="small" />}
          </>
        )}
        {quiet && focused && (
          <View
            pointerEvents="none"
            style={{
              position: 'absolute',
              inset: 0,
              borderRadius: foundation.radius.control,
              borderWidth: foundation.stroke.control,
              borderColor: colors.focus,
            }}
          />
        )}
      </View>
    </Pressable>
  );
}
