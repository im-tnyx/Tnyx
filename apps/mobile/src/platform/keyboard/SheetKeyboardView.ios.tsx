import type { ReactNode } from 'react';
import Animated, {
  useAnimatedKeyboard,
  useAnimatedStyle,
} from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../../core/theme';

export function SheetKeyboardView({ children }: { children: ReactNode }) {
  const { components } = useTheme();
  const { bottom } = useSafeAreaInsets();
  const { height } = useAnimatedKeyboard();

  // The outer safe area already reserves the home indicator. Follow the
  // keyboard on the UI thread without starting a second timing curve.
  const keyboardStyle = useAnimatedStyle(() => ({
    paddingBottom: Math.max(0, height.value - bottom),
  }));

  return (
    <Animated.View
      style={[
        { flex: 1, backgroundColor: components.sheet.background },
        keyboardStyle,
      ]}
    >
      {children}
    </Animated.View>
  );
}
