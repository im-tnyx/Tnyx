import { Platform, Text, type TextProps } from 'react-native';
import { useTheme } from '../../theme/ThemeProvider';
import { fontFamily } from '../../theme/fonts';
import { foundation } from '../../theme/tokens/foundation';

export function AppText({
  variant = 'body',
  children,
  ...props
}: TextProps & { variant?: keyof typeof foundation.type }) {
  const t = useTheme();
  const strong = ['title', 'label', 'wordmark', 'header'].includes(variant);
  const bold = variant === 'sheetTitle' || variant === 'brand';
  return (
    <Text
      {...props}
      style={[
        foundation.type[variant],
        {
          color: t.colors.textPrimary,
          fontFamily: fontFamily(
            t.preferences.font,
            t.fontReady,
            bold ? 'bold' : strong,
            Platform.OS,
          ),
          fontWeight: bold ? '700' : strong ? '600' : '400',
        },
        props.style,
      ]}
    >
      {children}
    </Text>
  );
}
