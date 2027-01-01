import { useCallback, useEffect, useState, useSyncExternalStore } from 'react';
import { AppState, BackHandler, Keyboard, View } from 'react-native';
import { useFocusEffect } from 'expo-router';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { foundation, useTheme } from '../../../core/theme';
import {
  AppText,
  Button,
  Card,
  IconButton,
  ScreenScaffold,
} from '../../../core/ui';
import { buildFlow } from '../flowEngine';
import { localToday } from '../birthDate';
import { OnboardingScreen } from '../OnboardingScreen';
import {
  resumeStep,
  startPreview,
  type PreviewSession,
  type PreviewStart,
} from '../setupDraft';
import { PreviewDraftStore } from './draftStore';
import { PreviewControls } from './PreviewControls';

const store = new PreviewDraftStore(AsyncStorage);
const { space } = foundation;
type Run = { session: PreviewSession; remember: boolean };

// The active sheet needs no extra render for each serialized keystroke.
function draftMode() {
  const { status, point } = store.getSnapshot();
  if (status === 'saveError') return 'error';
  return status === 'ready' && !point ? 'available' : 'busy';
}

function DraftActions({
  onResume,
}: {
  onResume: (session: PreviewSession) => void;
}) {
  const { point, status } = useSyncExternalStore(
    store.subscribe,
    store.getSnapshot,
  );
  const [confirm, setConfirm] = useState(false);
  if (status === 'ready' && !point) return null;
  const target = point && resumeStep(point, localToday());
  const message = {
    idle: 'Checking for a local draft…',
    loading: 'Checking for a local draft…',
    readError: 'Could not read your draft. Device saving is paused.',
    invalid:
      'This draft is damaged or uses another version. Clear it to save a new one.',
    ready: 'Local draft',
    saving: 'Saving local draft…',
    clearing: 'Clearing local draft…',
    slow: 'Storage is taking longer than usual. The change is still pending.',
    saveError: 'Save failed. Your latest edits are only in memory.',
    clearError: 'The draft could not be removed from this device.',
  }[status];
  const canClear = point || status === 'invalid';
  return (
    <Card style={{ gap: space.small, padding: space.medium }}>
      <AppText variant="label" accessibilityLiveRegion="polite">
        {message}
      </AppText>
      {canClear && confirm ? (
        <>
          <AppText variant="caption">
            Delete this sample draft from the device?
          </AppText>
          <Button title="Delete draft" expand onPress={store.clear} />
          <Button
            variant="quiet"
            title="Cancel"
            onPress={() => setConfirm(false)}
          />
        </>
      ) : (
        <>
          {point && target && (
            <Button
              expand
              title={`Resume · ${target.label}`}
              onPress={() => onResume({ ...point, start: target.id })}
            />
          )}
          {['readError', 'saveError', 'clearError'].includes(status) && (
            <Button
              variant="secondary"
              expand
              title="Retry"
              onPress={store.retry}
            />
          )}
          {!!canClear && (
            <Button
              variant="quiet"
              title="Clear draft"
              onPress={() => setConfirm(true)}
            />
          )}
        </>
      )}
    </Card>
  );
}

export function OnboardingPreview({
  initialStep,
  onHome,
  onGuest,
  onBack,
}: {
  initialStep?: PreviewStart;
  onHome: () => void;
  onBack: () => void;
  onGuest: () => void;
}) {
  const { colors } = useTheme();
  const [run, setRun] = useState<Run | null>(() => {
    if (!initialStep) return null;
    const { steps, showCelebration } = buildFlow('registered');
    const available =
      initialStep === 'email' ||
      initialStep === 'loginEmail' ||
      (initialStep === 'setupProgress' && showCelebration) ||
      steps.some(({ id }) => id === initialStep);
    return available
      ? { session: startPreview('New', initialStep), remember: false }
      : null;
  });
  const [complete, setComplete] = useState(false);
  const mode = useSyncExternalStore(store.subscribe, draftMode);

  useEffect(() => {
    void store.load();
    const listener = AppState.addEventListener('change', (state) => {
      if (state !== 'active') store.flush();
    });
    return () => {
      listener.remove();
      store.flush();
    };
  }, []);

  useFocusEffect(
    useCallback(() => {
      if (run) return;
      const back = BackHandler.addEventListener('hardwareBackPress', () => {
        onBack();
        return true;
      });
      return () => back.remove();
    }, [onBack, run]),
  );

  function exit(finished: boolean) {
    Keyboard.dismiss();
    if (run?.remember && !finished) store.flush();
    setComplete(finished);
    setRun(null);
    if (finished) onHome();
  }

  if (run) {
    return (
      <OnboardingScreen
        onExit={() => exit(false)}
        onHome={() => exit(true)}
        preview={{
          session: run.session,
          onCheckpoint: run.remember ? store.save : undefined,
          clearDraft: run.remember ? store.clearForHome : undefined,
          saveFailed: run.remember && mode === 'error',
        }}
      />
    );
  }

  return (
    <ScreenScaffold>
      <View style={{ gap: space.medium }}>
        <View style={{ gap: space.small }}>
          <View
            style={{
              flexDirection: 'row',
              alignItems: 'center',
              gap: space.small,
            }}
          >
            <IconButton
              accessibilityLabel="Back"
              name="arrow_back"
              onPress={onBack}
            />
            <AppText
              variant="header"
              accessibilityRole="header"
              style={{ flex: 1 }}
            >
              Onboarding preview
            </AppText>
          </View>
          <AppText
            variant="caption"
            style={{ color: colors.textSecondary }}
            accessibilityLiveRegion="polite"
          >
            {complete
              ? 'Preview complete. No account was created.'
              : 'Use sample data. Sign-in, SMS and sync are off.'}
          </AppText>
        </View>
        <DraftActions
          onResume={(session) => setRun({ session, remember: true })}
        />
        <PreviewControls
          onGuest={onGuest}
          onHome={onHome}
          canSave={mode === 'available'}
          onStart={(start, profile, remember) =>
            setRun({ session: startPreview(profile, start), remember })
          }
        />
      </View>
    </ScreenScaffold>
  );
}
