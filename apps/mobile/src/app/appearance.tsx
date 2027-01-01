import { router } from 'expo-router';
import { AppearanceScreen } from '../features/appearance/AppearanceScreen';

export default function AppearanceRoute() {
  return __DEV__ ? (
    <AppearanceScreen
      onWelcome={() => router.push('/welcome')}
      onPreview={() => router.push('/onboarding-preview')}
    />
  ) : null;
}
