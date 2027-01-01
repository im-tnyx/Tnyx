import { router } from 'expo-router';
import { onboardingConfig } from '../features/onboarding/onboardingConfig';
import { OnboardingScreen } from '../features/onboarding/OnboardingScreen';

function exitOnboarding() {
  if (router.canGoBack()) router.back();
  else router.replace('/');
}

export default function EmailRoute() {
  return __DEV__ ? (
    <OnboardingScreen
      onExit={exitOnboarding}
      onHome={() => router.replace(onboardingConfig.registered.destination)}
    />
  ) : null;
}
