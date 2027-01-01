import { router } from 'expo-router';
import { onboardingConfig } from '../features/onboarding/onboardingConfig';
import { OnboardingPreview } from '../features/onboarding/preview/OnboardingPreview';

function back() {
  if (router.canGoBack()) router.back();
  else router.replace('/welcome');
}

export default function PreviewRoute() {
  return __DEV__ ? (
    <OnboardingPreview
      onBack={back}
      onGuest={() => router.push('/guest')}
      onHome={() => router.push(onboardingConfig.registered.destination)}
    />
  ) : null;
}
