import { View, useWindowDimensions } from 'react-native';
import { useTheme } from '../../theme';
import { AppText } from '../typography/AppText';
import { WheelColumn, type WheelColumnProps } from './WheelColumn';

export type WheelPickerColumn = WheelColumnProps & {
  // Keep the ID stable during selection. Change it for a new numeric scale.
  id: string;
  separatorBefore?: 'decimal' | 'divider';
};

type WheelPickerProps = {
  columns: readonly [WheelPickerColumn, ...WheelPickerColumn[]];
};

// One shared selection surface. Separators sit on column boundaries so a
// decimal or unit change cannot shift column centers or reduce touch areas.
export function WheelPicker({ columns }: WheelPickerProps) {
  const {
    components: { wheel },
  } = useTheme();
  const { fontScale } = useWindowDimensions();
  const scale = Math.min(wheel.maxFontScale, Math.max(1, fontScale));

  return (
    <View
      style={{
        flexDirection: 'row',
        direction: 'ltr',
        alignItems: 'center',
        alignSelf: 'center',
        height: wheel.height,
        // Let the available width cap the preferred size on small screens.
        // A fixed minWidth would override maxWidth in Yoga.
        width: columns.length * wheel.columnMinWidth * scale,
        minWidth: wheel.width,
        maxWidth: '100%',
      }}
    >
      <View
        pointerEvents="none"
        style={{
          position: 'absolute',
          width: '100%',
          height: wheel.selectionHeight,
          backgroundColor: wheel.selectionColor,
          borderWidth: 1,
          borderColor: wheel.selectionBorder,
          borderRadius: wheel.selectionRadius,
        }}
      />
      {columns.map(({ id, separatorBefore, ...column }, i) => (
        <View
          key={id}
          style={{ flex: 1, height: wheel.height, justifyContent: 'center' }}
        >
          <WheelColumn {...column} />
          {i > 0 && separatorBefore && (
            <View
              accessibilityElementsHidden
              importantForAccessibility="no-hide-descendants"
              pointerEvents="none"
              style={{
                position: 'absolute',
                left: 0,
                width: 0,
                alignItems: 'center',
              }}
            >
              {separatorBefore === 'decimal' ? (
                <AppText
                  accessible={false}
                  variant="header"
                  maxFontSizeMultiplier={wheel.maxFontScale}
                  style={{
                    width: wheel.fontSize,
                    fontSize: wheel.fontSize,
                    textAlign: 'center',
                  }}
                >
                  .
                </AppText>
              ) : (
                <View
                  style={{
                    width: 1,
                    height: wheel.dividerHeight,
                    backgroundColor: wheel.dividerColor,
                  }}
                />
              )}
            </View>
          )}
        </View>
      ))}
    </View>
  );
}
