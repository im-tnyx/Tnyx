import { ActivityIndicator, View, StyleSheet } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppText, Button, ScreenScaffold } from '../../core/ui';
import { foundation, useTheme } from '../../core/theme';

export function WelcomeScreen({
  onAppearance,
  onStart,
  onLogin,
  onGuest,
}: {
  onAppearance: () => void;
  onStart: () => void;
  onLogin: () => void;
  onGuest: () => void;
}) {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  const showControls = t.hydrated && t.fontStatus !== 'loading';
  // Reserve the controls' layout during startup so the brand stays in position.
  const startupProps = {
    pointerEvents: showControls ? ('auto' as const) : ('none' as const),
    accessibilityElementsHidden: !showControls,
    importantForAccessibility: showControls
      ? ('auto' as const)
      : ('no-hide-descendants' as const),
  };
  return (
    <ScreenScaffold layout="full">
      <View
        {...startupProps}
        style={{
          opacity: showControls ? 1 : 0,
          flexDirection: 'row',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
        }}
      >
        <Button
          variant="quiet"
          placement="top"
          title="Appearance"
          accessibilityHint="Returns to the development appearance controls."
          onPress={onAppearance}
        />
        <View style={{ alignItems: 'flex-end', flexGrow: 1 }}>
          <Button
            variant="quiet"
            placement="top"
            title="Skip for now"
            trailingIcon="arrow_forward"
            accessibilityHint="Opens guest setup without an account."
            onPress={onGuest}
          />
        </View>
      </View>
      <View
        style={{
          flexGrow: 1,
          justifyContent: 'center',
          gap: foundation.space.small,
        }}
      >
        <AppText
          variant="wordmark"
          accessibilityRole="header"
          style={{ textAlign: 'center' }}
        >
          TNYX
        </AppText>
        <View>
          <AppText
            accessibilityElementsHidden={!showControls}
            importantForAccessibility={
              showControls ? 'auto' : 'no-hide-descendants'
            }
            style={{ textAlign: 'center', opacity: showControls ? 1 : 0 }}
          >
            Your training. Your progress.
          </AppText>
          {!showControls && (
            <ActivityIndicator
              accessibilityLabel="Loading TNYX"
              accessibilityRole="progressbar"
              size="small"
              color={t.colors.textPrimary}
              style={StyleSheet.absoluteFill}
            />
          )}
        </View>
      </View>
      <View {...startupProps} style={{ opacity: showControls ? 1 : 0 }}>
        <Button
          title="Get Started"
          variant="primary"
          expand
          accessibilityHint="Opens the email address step."
          onPress={onStart}
        />
        <View
          style={{
            flexDirection: 'row',
            flexWrap: 'wrap',
            alignItems: 'center',
            justifyContent: 'center',
            gap: foundation.space.small,
            paddingTop: foundation.space.small,
            paddingBottom: insets.bottom + foundation.space.inset,
          }}
        >
          <AppText>Already have an account?</AppText>
          <Button
            title="Log In"
            variant="quiet"
            placement="inline"
            accessibilityHint="Opens the email step for login."
            onPress={onLogin}
          />
        </View>
      </View>
    </ScreenScaffold>
  );
}
