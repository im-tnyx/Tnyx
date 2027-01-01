import { router } from 'expo-router';
import { WelcomeScreen } from '../features/welcome/WelcomeScreen';

export default function WelcomeRoute() {
  return __DEV__ ? (
    <WelcomeScreen
      onAppearance={() => router.replace('/appearance')}
      onGuest={() => router.push('/guest')}
      onStart={() => router.push('/email')}
      onLogin={() => router.push('/login')}
    />
  ) : null;
}
