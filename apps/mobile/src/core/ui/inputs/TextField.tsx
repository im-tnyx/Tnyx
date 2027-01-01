import { useState, type Ref } from 'react';
import {
  Platform,
  StyleSheet,
  TextInput,
  View,
  type TextInputProps,
  type TextInputInstance,
} from 'react-native';
import { useTheme } from '../../theme/ThemeProvider';
import { fontFamily } from '../../theme/fonts';
import { foundation } from '../../theme/tokens/foundation';
import { Icon } from '../icons/Icon';
import type { IconName } from '../icons/iconRegistry';
import { IconButton } from '../icons/IconButton';
import { OtpSlots } from './OtpSlots';
import { AppText } from '../typography/AppText';

type FieldProps = Omit<
  TextInputProps,
  'style' | 'placeholderTextColor' | 'multiline' | 'secureTextEntry'
> & {
  variant?: 'outlined' | 'filled' | 'plain';
  accessibilityLabel: string;
  ref?: Ref<TextInputInstance>;
  codeLength?: number;
  leadingIcon?: IconName;
  helperText?: string;
  error?: string;
} & (
    | {
        multiline?: false;
        secureTextEntry?: boolean;
        passwordVisibility?: never;
      }
    | {
        multiline?: false;
        secureTextEntry?: never;
        passwordVisibility: { visible: boolean; onToggle: () => void };
        codeLength?: never;
      }
    | { multiline: true; secureTextEntry?: never; passwordVisibility?: never }
  );

export function TextField({
  variant = 'outlined',
  codeLength,
  leadingIcon,
  passwordVisibility,
  onFocus,
  onBlur,
  error,
  helperText,
  editable = true,
  readOnly,
  multiline = false,
  accessibilityHint,
  accessibilityState,
  ...props
}: FieldProps) {
  const t = useTheme();
  const field = t.components.field;
  const [focused, setFocused] = useState(false);
  const treatment = field.variants[variant];
  const message = error || helperText;
  const code = props.value ?? '';
  const slots = codeLength !== undefined;
  const disabled = !editable;
  return (
    <View style={{ gap: foundation.space.small }}>
      <View>
        <TextInput
          {...props}
          secureTextEntry={
            passwordVisibility
              ? !passwordVisibility.visible
              : props.secureTextEntry
          }
          accessibilityHint={
            [message, accessibilityHint].filter(Boolean).join('. ') || undefined
          }
          accessibilityState={{ ...accessibilityState, disabled }}
          underlineColorAndroid="transparent"
          cursorColor={field.focus}
          caretHidden={slots || props.caretHidden}
          selectionColor={slots ? 'transparent' : props.selectionColor}
          editable={editable}
          readOnly={readOnly || undefined}
          multiline={multiline}
          onFocus={(event) => {
            setFocused(true);
            onFocus?.(event);
          }}
          onBlur={(event) => {
            setFocused(false);
            onBlur?.(event);
          }}
          placeholderTextColor={t.colors.textSecondary}
          style={{
            ...(slots ? StyleSheet.absoluteFill : undefined),
            minHeight: multiline
              ? foundation.type.body.lineHeight * 3 +
                2 * treatment.paddingVertical
              : field.minHeight,
            paddingHorizontal: treatment.paddingHorizontal,
            ...(leadingIcon
              ? {
                  paddingStart:
                    treatment.paddingHorizontal +
                    foundation.iconSize.medium +
                    foundation.space.small,
                }
              : undefined),
            ...(passwordVisibility
              ? { paddingEnd: foundation.controlMin + foundation.space.small }
              : undefined),
            paddingVertical: treatment.paddingVertical,
            fontSize: treatment.fontSize,
            fontFamily: fontFamily(
              t.preferences.font,
              t.fontReady,
              false,
              Platform.OS,
            ),
            textAlignVertical: multiline ? 'top' : 'center',
            backgroundColor: treatment.background,
            color: slots
              ? 'transparent'
              : disabled
                ? t.colors.textMuted
                : t.colors.textPrimary,
            borderRadius: field.radius,
            borderWidth: treatment.borderWidth,
            borderColor: focused && !disabled ? field.focus : field.border,
          }}
        />
        {leadingIcon && (
          <View
            pointerEvents="none"
            style={{
              position: 'absolute',
              start: treatment.paddingHorizontal,
              top: 0,
              bottom: 0,
              justifyContent: 'center',
            }}
          >
            <Icon name={leadingIcon} tone="textMuted" />
          </View>
        )}
        {passwordVisibility && (
          <View
            style={{
              position: 'absolute',
              end: 0,
              top: 0,
              bottom: 0,
              justifyContent: 'center',
            }}
          >
            <IconButton
              name={
                passwordVisibility.visible ? 'visibility_off' : 'visibility'
              }
              accessibilityLabel={
                passwordVisibility.visible ? 'Hide password' : 'Show password'
              }
              disabled={disabled}
              onPress={passwordVisibility.onToggle}
            />
          </View>
        )}
        {slots && (
          <OtpSlots
            value={code}
            length={codeLength}
            focused={focused && !disabled && !readOnly}
          />
        )}
      </View>
      {message ? (
        <AppText
          accessibilityRole={error ? 'alert' : undefined}
          accessibilityLiveRegion={error ? 'polite' : undefined}
          variant="caption"
        >
          {message}
        </AppText>
      ) : null}
    </View>
  );
}
