import { I18nManager, Image } from 'react-native';
import { foundation, useTheme } from '../../theme';
import { iconRegistry, type IconName } from './iconRegistry';

type IconProps = {
  name: IconName;
  size?: keyof typeof foundation.iconSize;
  tone?:
    | 'accent'
    | 'textPrimary'
    | 'textSecondary'
    | 'textMuted'
    | 'actionForeground'
    | 'onAccent';
  accessibilityLabel?: string;
};

export function Icon({
  name,
  size = 'medium',
  tone = 'textPrimary',
  accessibilityLabel,
}: IconProps) {
  const { colors } = useTheme();
  const icon = iconRegistry[name];
  const dimension = foundation.iconSize[size];
  const labelled = !!accessibilityLabel;
  return (
    <Image
      source={icon.source}
      accessible={labelled}
      accessibilityRole={labelled ? 'image' : undefined}
      accessibilityLabel={accessibilityLabel}
      importantForAccessibility={labelled ? 'yes' : 'no'}
      resizeMode="contain"
      style={{
        width: dimension,
        height: dimension,
        tintColor: colors[tone],
        transform:
          icon.mirrorInRTL && I18nManager.isRTL ? [{ scaleX: -1 }] : undefined,
      }}
    />
  );
}
