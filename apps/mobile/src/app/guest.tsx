import { Redirect, router } from 'expo-router';
import { OnboardingScreen } from '../features/onboarding/OnboardingScreen';
import { onboardingConfig } from '../features/onboarding/onboardingConfig';

function exitGuest() {
  if (router.canGoBack()) router.back();
  else router.replace('/welcome');
}

export default function GuestRoute() {
  if (!__DEV__) return null;
  const { steps, destination } = onboardingConfig.guest;
  if (!steps.length) return <Redirect href={destination} />;
  return (
    <OnboardingScreen
      mode="guest"
      onExit={exitGuest}
      onHome={() => router.replace(destination)}
    />
  );
}
