import { useState } from 'react';
import { View } from 'react-native';
import { foundation, useTheme } from '../../../core/theme';
import { AppText, Button, SegmentedControl } from '../../../core/ui';
import { buildFlow, type SampleProfile } from '../flowEngine';
import type { PreviewStart } from '../setupDraft';

const profiles = [
  { value: 'New' },
  { value: 'Partial' },
  { value: 'Ready' },
] as const;
const provided = [
  { value: 'Username', spoken: 'Username' },
  { value: 'Mobile', spoken: 'Mobile' },
  { value: 'Both', spoken: 'Both' },
] as const;
const storage = [{ value: 'Off' }, { value: 'Device' }] as const;
const { space } = foundation;
const row = {
  flexDirection: 'row',
  flexWrap: 'wrap',
  gap: space.small,
} as const;

export function PreviewControls({
  canSave,
  onGuest,
  onHome,
  onStart,
}: {
  canSave: boolean;
  onGuest: () => void;
  onHome: () => void;
  onStart: (
    start: PreviewStart,
    profile: SampleProfile,
    remember: boolean,
  ) => void;
}) {
  const { colors } = useTheme();
  const [account, setAccount] =
    useState<(typeof profiles)[number]['value']>('New');
  const [known, setKnown] =
    useState<(typeof provided)[number]['value']>('Mobile');
  const [save, setSave] = useState<(typeof storage)[number]['value']>('Off');
  const profile = account === 'Partial' ? known : account;
  const { steps, showCelebration } = buildFlow('registered', profile);
  const first = steps[0];
  const remember = !!first && canSave && save === 'Device';

  function open(start: PreviewStart) {
    onStart(start, profile, remember && start !== 'loginEmail');
  }

  return (
    <>
      <View style={{ gap: space.small }}>
        <AppText variant="label" accessibilityRole="header">
          Sample account
        </AppText>
        <SegmentedControl
          fullWidth
          label="Sample account"
          options={profiles}
          value={account}
          onSelect={setAccount}
        />
        {account === 'Partial' && (
          <>
            <AppText variant="caption">Already provided</AppText>
            <SegmentedControl
              fullWidth
              label="Already provided"
              options={provided}
              value={known}
              onSelect={setKnown}
            />
          </>
        )}
        <AppText variant="caption" style={{ color: colors.textSecondary }}>
          {first
            ? `Start with ${first.label}. ${steps.length > 1 ? `Finish with ${steps.at(-1)!.label}.` : 'One setup step.'}`
            : 'No setup questions. Continue to Home.'}
        </AppText>
      </View>
      <View style={{ gap: space.small }}>
        {first &&
          (canSave ? (
            <>
              <SegmentedControl
                label="Local draft"
                options={storage}
                value={save}
                onSelect={setSave}
              />
              <AppText
                variant="caption"
                style={{ color: colors.textSecondary }}
              >
                {remember
                  ? 'Registered samples stay unencrypted until finished or cleared. Email, password, code and mobile are excluded. Guest stays temporary.'
                  : 'Choose Device to resume a registered sample later.'}
              </AppText>
            </>
          ) : (
            <AppText variant="caption" style={{ color: colors.textSecondary }}>
              New previews are temporary. Device saving is off.
            </AppText>
          ))}
        <Button
          expand
          title={
            first
              ? `Start setup · ${steps.length} ${steps.length === 1 ? 'step' : 'steps'}`
              : 'Go to Home'
          }
          onPress={first ? () => open(first.id) : onHome}
        />
        <View style={row}>
          <View style={{ flex: 1 }}>
            <Button
              expand
              variant="secondary"
              title="Sign up"
              onPress={() => open('email')}
            />
          </View>
          <View style={{ flex: 1 }}>
            <Button
              expand
              variant="secondary"
              title="Log in"
              onPress={() => open('loginEmail')}
            />
          </View>
          <View style={{ flex: 1 }}>
            <Button
              expand
              variant="secondary"
              title="Guest"
              accessibilityHint="Opens a temporary run with no account or device draft."
              onPress={onGuest}
            />
          </View>
        </View>
      </View>
      {first && (
        <View style={{ gap: space.small }}>
          <View
            style={{
              ...row,
              alignItems: 'baseline',
              justifyContent: 'space-between',
            }}
          >
            <AppText variant="label" accessibilityRole="header">
              Jump to a screen
            </AppText>
            <AppText variant="caption" style={{ color: colors.textSecondary }}>
              Earlier answers use samples.
            </AppText>
          </View>
          <View style={row}>
            {[
              ...steps,
              ...(showCelebration
                ? [{ id: 'setupProgress' as const, label: 'Setup progress' }]
                : []),
            ].map(({ id, label }) => (
              <View key={id} style={{ flexGrow: 1, flexBasis: '47%' }}>
                <Button
                  variant="secondary"
                  expand
                  title={label}
                  onPress={() => open(id)}
                />
              </View>
            ))}
          </View>
        </View>
      )}
    </>
  );
}
