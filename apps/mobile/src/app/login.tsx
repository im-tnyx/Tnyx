import { router } from 'expo-router';
import { OnboardingScreen } from '../features/onboarding/OnboardingScreen';

function exitLogin() {
  if (router.canGoBack()) router.back();
  else router.replace('/');
}

export default function LoginRoute() {
  return __DEV__ ? <OnboardingScreen mode="login" onExit={exitLogin} /> : null;
}
