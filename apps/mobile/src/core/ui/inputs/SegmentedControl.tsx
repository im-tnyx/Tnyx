import { useState } from 'react';
import { Pressable, useWindowDimensions, View } from 'react-native';
import { foundation, useTheme } from '../../theme';
import { AppText } from '../typography/AppText';

type Segment<T extends string> = {
  value: T;
  spoken?: string;
};

export function SegmentedControl<T extends string>({
  label,
  fullWidth = false,
  options,
  value,
  onSelect,
}: {
  label: string;
  fullWidth?: boolean;
  options: readonly [Segment<T>, Segment<T>, ...Segment<T>[]];
  value: T;
  onSelect: (value: T) => void;
}) {
  const { colors, components } = useTheme();
  const { space, radius, controlMin, stroke } = foundation;
  const { fontScale } = useWindowDimensions();
  const maxWidth = controlMin * 5;
  const minWidth = Math.max(controlMin * 3, controlMin * 2 * fontScale);
  // Only the painted surfaces are inset. Each radio keeps its full touch area.
  const trackInset = (fullWidth ? space.small : space.inset) / 2;
  const selectionInset = stroke.control;
  const [focused, setFocused] = useState<T | null>(null);

  return (
    <View
      style={{
        flexDirection: 'row',
        flexWrap: 'wrap',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: space.small,
      }}
    >
      {!fullWidth && (
        <AppText
          variant="label"
          style={{ fontSize: foundation.type.body.fontSize }}
        >
          {label}
        </AppText>
      )}
      <View
        accessibilityRole="radiogroup"
        accessibilityLabel={label}
        style={{
          flexDirection: 'row',
          width: fullWidth ? '100%' : '50%',
          minWidth: fullWidth ? undefined : Math.min(minWidth, maxWidth),
          maxWidth: fullWidth ? undefined : maxWidth,
        }}
      >
        <View
          pointerEvents="none"
          style={{
            position: 'absolute',
            top: trackInset,
            bottom: trackInset,
            left: 0,
            right: 0,
            backgroundColor: colors.surfaceRaised,
            borderRadius: radius.pill,
          }}
        />
        {options.map((option) => {
          const selected = option.value === value;
          const foreground = selected ? colors.onAccent : colors.textPrimary;
          return (
            <Pressable
              key={option.value}
              accessibilityRole="radio"
              accessibilityLabel={
                option.spoken ? `${label}, ${option.spoken}` : option.value
              }
              accessibilityState={{ checked: selected }}
              onPress={() => onSelect(option.value)}
              onFocus={() => setFocused(option.value)}
              onBlur={() => setFocused(null)}
              style={({ pressed }) => ({
                flex: 1,
                minHeight: controlMin,
                paddingVertical: trackInset + selectionInset,
                paddingHorizontal: selectionInset,
                opacity: pressed ? components.action.pressedOpacity : 1,
              })}
            >
              <View
                style={{
                  flexGrow: 1,
                  justifyContent: 'center',
                  paddingHorizontal: space.small / 2 - selectionInset,
                  borderRadius: radius.pill,
                  borderWidth: stroke.control,
                  borderColor:
                    focused === option.value ? foreground : 'transparent',
                  backgroundColor: selected ? colors.accent : 'transparent',
                }}
              >
                <AppText
                  variant="label"
                  numberOfLines={fullWidth ? 1 : undefined}
                  adjustsFontSizeToFit={fullWidth}
                  style={{ textAlign: 'center', color: foreground }}
                >
                  {option.value}
                </AppText>
              </View>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}
