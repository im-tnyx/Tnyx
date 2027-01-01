import type { ReactNode } from 'react';
import { ScrollView, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { foundation, useTheme } from '../../theme';

export function ScreenScaffold({
  children,
  layout = 'standard',
}: {
  children: ReactNode;
  layout?: 'standard' | 'full';
}) {
  const t = useTheme();
  if (layout === 'full') {
    return (
      <ScrollView
        style={{ flex: 1, backgroundColor: t.colors.canvas }}
        bounces={false}
        automaticallyAdjustContentInsets={false}
        contentInsetAdjustmentBehavior="never"
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ flexGrow: 1 }}
      >
        <SafeAreaView
          edges={{
            top: 'additive',
            left: 'additive',
            right: 'additive',
            bottom: 'off',
          }}
          style={{ flexGrow: 1, paddingTop: foundation.space.inset }}
        >
          <View
            style={{
              flexGrow: 1,
              width: '100%',
              maxWidth: foundation.contentMax,
              alignSelf: 'center',
              paddingHorizontal: foundation.space.large,
              gap: foundation.space.large,
            }}
          >
            {children}
          </View>
        </SafeAreaView>
      </ScrollView>
    );
  }
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: t.colors.canvas }}>
      <ScrollView
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{
          width: '100%',
          maxWidth: foundation.contentMax,
          alignSelf: 'center',
          padding: foundation.space.large,
          gap: foundation.space.section,
        }}
      >
        {children}
      </ScrollView>
    </SafeAreaView>
  );
}
