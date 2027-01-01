import { router } from 'expo-router';
import { appConfig } from '../features/onboarding/preview/appConfig';
import { OnboardingPreview } from '../features/onboarding/preview/OnboardingPreview';
import GuestRoute from './guest';
import { onboardingConfig } from '../features/onboarding/onboardingConfig';
import WelcomeRoute from './welcome';

export default function IndexRoute() {
  if (!__DEV__) return null;
  const { startAt } = appConfig;
  if (startAt === 'guest') return <GuestRoute />;
  if (startAt === 'welcome') return <WelcomeRoute />;
  return (
    <OnboardingPreview
      onGuest={() => router.push('/guest')}
      onHome={() => router.push(onboardingConfig.registered.destination)}
      initialStep={startAt === 'preview' ? undefined : startAt}
      onBack={() => router.replace('/welcome')}
    />
  );
}
