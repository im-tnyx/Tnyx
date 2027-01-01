import type { ReactNode } from 'react';
import { Keyboard, Pressable, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { SheetKeyboardView } from '../../../platform/keyboard/SheetKeyboardView';
import { foundation, useTheme } from '../../theme';

// This surface stays mounted. Background taps dismiss only the keyboard.
export function BottomSheet({
  header,
  aboveSheet,
  compact = false,
  immersive = false,
  children,
}: {
  header: ReactNode;
  aboveSheet?: ReactNode;
  compact?: boolean;
  immersive?: boolean;
  children: ReactNode;
}) {
  const {
    colors,
    components: { sheet },
  } = useTheme();
  const { space, contentMax } = foundation;
  // Keep the header and primary action mounted on the full-screen result.
  const backgroundColor = immersive ? colors.canvas : sheet.background;
  return (
    <SafeAreaView edges={['bottom']} style={{ flex: 1, backgroundColor }}>
      {/* Extend the sheet under the rounded corners of the iOS keyboard. */}
      <SheetKeyboardView>
        <Pressable
          accessible={false}
          focusable={false}
          onPress={Keyboard.dismiss}
          style={{ flex: 1 }}
        >
          <SafeAreaView
            edges={['top', 'left', 'right']}
            style={{
              flex: 1,
              backgroundColor: colors.canvas,
              justifyContent: 'space-between',
            }}
          >
            {header}
            {aboveSheet}
            <View
              style={{
                flexShrink: 1,
                backgroundColor,
                borderTopLeftRadius: sheet.radius,
                borderTopRightRadius: sheet.radius,
                paddingHorizontal: space.large,
                paddingTop: immersive
                  ? 0
                  : compact
                    ? space.inset
                    : space.medium,
              }}
            >
              <View
                style={{
                  width: '100%',
                  maxWidth: contentMax,
                  alignSelf: 'center',
                  flexShrink: 1,
                  paddingBottom: compact ? space.small : space.medium,
                  gap: compact ? space.small / 2 : space.small,
                }}
              >
                {children}
              </View>
            </View>
          </SafeAreaView>
        </Pressable>
      </SheetKeyboardView>
    </SafeAreaView>
  );
}
