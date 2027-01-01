import { View } from 'react-native';
import {
  AppText,
  Button,
  Card,
  ChoiceButton,
  ScreenScaffold,
} from '../../core/ui';
import {
  useTheme,
  accents,
  fonts,
  foundation,
  modes,
  surfaces,
  type Preferences,
} from '../../core/theme';
function Choices<K extends keyof Preferences>({
  name,
  values,
  label,
}: {
  name: K;
  values: readonly Preferences[K][];
  label: string;
}) {
  const t = useTheme();
  return (
    <View style={{ gap: foundation.space.small }}>
      <AppText variant="label" accessibilityRole="header">
        {label}
      </AppText>
      {values.map((value) => (
        <ChoiceButton
          key={value}
          title={
            value === 'system' && name === 'font'
              ? 'System Font'
              : value[0]!.toUpperCase() + value.slice(1)
          }
          selected={t.preferences[name] === value}
          onPress={() => t.update({ [name]: value })}
        />
      ))}
    </View>
  );
}
export function AppearanceScreen({
  onWelcome,
  onPreview,
}: {
  onWelcome: () => void;
  onPreview: () => void;
}) {
  const t = useTheme();
  return (
    <ScreenScaffold>
      <AppText variant="label">TNYX / DEVELOPMENT PREVIEW</AppText>
      <AppText variant="title" accessibilityRole="header">
        Make room for movement.
      </AppText>
      <AppText>
        Your training, at your pace. No account connection or workout data is
        collected or saved.
      </AppText>
      <Button
        variant="primary"
        expand
        title="Open Welcome preview"
        onPress={onWelcome}
      />
      <Button
        variant="secondary"
        expand
        title="Onboarding preview"
        onPress={onPreview}
      />
      <Card>
        <AppText variant="title" accessibilityRole="header">
          Appearance
        </AppText>
        <AppText>
          Monochrome at the foundation. These preferences stay on this device.
        </AppText>
        <Choices name="mode" values={modes} label="Theme" />
        <Choices name="accent" values={accents} label="Accent" />
        <Choices name="font" values={fonts} label="Font" />
        <Choices name="surface" values={surfaces} label="Surface" />
        <AppText variant="caption">
          Resolved theme: {t.mode}. Material:{' '}
          {t.material === 'glass' ? 'Liquid Glass' : 'Solid'}
          {t.preferences.surface === 'glass' && t.material === 'solid'
            ? ' (Glass unavailable or reduced transparency)'
            : ''}
          .
        </AppText>
        {t.fontStatus !== 'ready' && (
          <AppText accessibilityLiveRegion="polite">
            {t.fontStatus === 'loading'
              ? 'Font loading. System Font remains readable.'
              : 'Font could not load. Using System Font.'}
          </AppText>
        )}
        {t.fontStatus === 'error' && (
          <Button
            variant="secondary"
            expand
            title="Retry font"
            onPress={t.retryFont}
          />
        )}
        <Button
          variant="secondary"
          expand
          title="Use System Font"
          onPress={() => t.update({ font: 'system' })}
        />
        {(t.readError !== '' || t.readStatus === 'reading') && (
          <>
            <AppText accessibilityLiveRegion="polite">
              {t.readStatus === 'reading'
                ? 'Reading saved appearance…'
                : t.readError}
            </AppText>
            <Button
              variant="secondary"
              expand
              title="Retry reading preferences"
              loading={t.readStatus === 'reading'}
              onPress={() => {
                void t.retryRead();
              }}
            />
          </>
        )}
        <AppText accessibilityLiveRegion="polite">
          {t.saveError ||
            (t.saving
              ? 'Saving appearance…'
              : t.pendingChanges
                ? t.readStatus === 'ready'
                  ? 'Changes are not saved. Save pending appearance to keep them.'
                  : 'Changes are temporary. Recover saved preferences before saving.'
                : t.saved
                  ? 'Appearance saved.'
                  : t.readStatus === 'ready'
                    ? 'Appearance ready. No pending changes.'
                    : 'Saved appearance is unknown; temporary defaults are not saved.')}
        </AppText>
        {t.saveError !== '' && !t.saving && (
          <Button
            variant="secondary"
            expand
            title="Retry saving appearance"
            onPress={t.retrySave}
          />
        )}
        {t.pendingChanges &&
          t.readStatus === 'ready' &&
          !t.saving &&
          !t.saveError && (
            <Button
              variant="secondary"
              expand
              title="Save pending appearance"
              onPress={t.retrySave}
            />
          )}
        <Button
          variant="secondary"
          expand
          title="Reset to Monochrome"
          onPress={t.reset}
        />
      </Card>
      <AppText variant="caption">
        Development only. Workouts, accounts and production release remain
        outside this preview.
      </AppText>
    </ScreenScaffold>
  );
}
