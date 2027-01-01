import { useState } from 'react';
import { Pressable, View } from 'react-native';
import Animated, { useReducedMotion } from 'react-native-reanimated';
import { foundation, useTheme } from '../../theme';
import { Icon } from '../icons/Icon';
import type { IconName } from '../icons/iconRegistry';
import { AppText } from '../typography/AppText';

export function ChoiceCard({
  title,
  subtitle,
  badge,
  accessibilityLabel,
  icon,
  selected,
  tile = false,
  onPress,
}: {
  title: string;
  subtitle?: string;
  badge?: string;
  accessibilityLabel?: string;
  icon: IconName;
  selected: boolean;
  tile?: boolean;
  onPress: () => void;
}) {
  const { colors, components } = useTheme();
  const { space, radius, motion } = foundation;
  const { choice } = components;
  const [focused, setFocused] = useState(false);
  const reduced = useReducedMotion();
  const border = focused ? 3 : 1.5;
  const symbol = (
    <Icon
      name={icon}
      size={tile ? 'medium' : 'choice'}
      tone={selected ? 'accent' : 'textSecondary'}
    />
  );
  const indicator = (
    <View
      style={{
        width: choice.indicator,
        height: choice.indicator,
        borderRadius: radius.pill,
        alignItems: 'center',
        justifyContent: 'center',
        borderWidth: selected ? 0 : foundation.stroke.control,
        borderColor: colors.surfaceBorder,
        backgroundColor: selected ? colors.accent : 'transparent',
      }}
    >
      {selected && <Icon name="check" size="small" tone="onAccent" />}
    </View>
  );
  const label = (
    <AppText
      variant="label"
      style={{ fontSize: foundation.type.body.fontSize }}
    >
      {title}
    </AppText>
  );
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityLabel={
        accessibilityLabel ??
        [title, badge, subtitle].filter(Boolean).join(', ')
      }
      accessibilityState={{ checked: selected }}
      onPress={onPress}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      style={({ pressed }) => ({
        flex: tile ? 1 : undefined,
        opacity: pressed ? components.action.pressedOpacity : 1,
      })}
    >
      <Animated.View
        style={{
          flexGrow: 1,
          flexDirection: tile ? 'column' : 'row',
          alignItems: tile ? 'stretch' : 'center',
          justifyContent: 'space-between',
          minHeight: tile ? choice.tileHeight : choice.rowHeight,
          gap: space.inset,
          paddingHorizontal: space.inset - border,
          paddingVertical: (tile ? space.inset : space.small) - border,
          borderRadius: tile ? radius.card : radius.choice,
          borderWidth: border,
          borderColor: focused
            ? colors.focusRing
            : selected
              ? colors.accent
              : tile
                ? colors.surfaceBorder
                : 'transparent',
          backgroundColor: selected ? colors.selectionTint : 'transparent',
          transitionProperty: ['backgroundColor', 'borderColor'],
          transitionDuration: reduced ? 0 : motion.selection,
        }}
      >
        {tile ? (
          <>
            <View
              style={{
                flexDirection: 'row',
                alignItems: 'center',
                justifyContent: 'space-between',
              }}
            >
              {symbol}
              {indicator}
            </View>
            {label}
          </>
        ) : (
          <>
            {symbol}
            <View style={{ flex: 1 }}>
              <View
                style={{
                  flexDirection: 'row',
                  flexWrap: 'wrap',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  columnGap: space.small,
                }}
              >
                {label}
                {!!badge && (
                  <AppText
                    variant="label"
                    style={{
                      ...foundation.type.caption,
                      color: colors.textSecondary,
                      fontVariant: ['tabular-nums'],
                    }}
                  >
                    {badge}
                  </AppText>
                )}
              </View>
              {!!subtitle && (
                <AppText
                  variant="caption"
                  style={{ color: colors.textSecondary }}
                >
                  {subtitle}
                </AppText>
              )}
            </View>
            {indicator}
          </>
        )}
      </Animated.View>
    </Pressable>
  );
}
