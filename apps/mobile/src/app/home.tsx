import { useCallback } from 'react';
import { BackHandler, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { useTheme } from '../core/theme';

function leaveHome() {
  if (router.canGoBack()) router.back();
  else router.replace('/welcome');
  return true;
}

function BlankHome() {
  const { colors } = useTheme();
  useFocusEffect(
    useCallback(() => {
      const back = BackHandler.addEventListener('hardwareBackPress', leaveHome);
      return () => back.remove();
    }, []),
  );
  return (
    <View
      accessible
      accessibilityLabel="Home"
      onAccessibilityEscape={leaveHome}
      style={{ flex: 1, backgroundColor: colors.canvas }}
    />
  );
}

export default function HomeRoute() {
  return __DEV__ ? <BlankHome /> : null;
}
