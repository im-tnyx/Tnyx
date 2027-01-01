import { useWindowDimensions } from 'react-native';
import { heightReading, weightReading } from '../../core/measurements';
import {
  Button,
  IconButton,
  TextField,
  DateWheel,
  HeightWheel,
  WeightWheel,
  type IconName,
} from '../../core/ui';
import { OnboardingSheet } from './components/OnboardingSheet';
import { SetupProgressStep } from './steps/SetupProgressStep';
import { ProfilePreview } from './components/ProfilePreview';
import { ageInYears, firstYear } from './birthDate';
import {
  usernameMin,
  usernameMax,
  passwordMin,
  passwordMax,
} from './validation';
import { displayedUnits } from './units';
import { activityChoices } from './setupChoices';
import { ActivityLevelStep } from './steps/ActivityLevelStep';
import { emailStep } from './steps/EmailStep';
import { fullNameStep } from './steps/FullNameStep';
import { GoalStep } from './steps/GoalStep';
import { MobileNumberField, mobileNumberStep } from './steps/MobileNumberStep';
import { otpStep } from './steps/OtpStep';
import { passwordStep } from './steps/PasswordStep';
import { SexStep } from './steps/SexStep';
import { UnitsStep } from './steps/UnitsStep';
import { usernameStep } from './steps/UsernameStep';
import {
  useOnboarding,
  type EntryMode,
  type FlowPreview,
} from './useOnboarding';

const previewInput = {
  variant: 'plain',
  autoCapitalize: 'none',
  autoComplete: 'off',
  importantForAutofill: 'no',
  textContentType: 'none',
  autoCorrect: false,
  submitBehavior: 'submit',
} as const;

type ScreenFlow = Omit<
  ReturnType<typeof useOnboarding>,
  'input' | 'loginPasswordInput'
>;

function profileDetails(flow: ScreenFlow) {
  const details: { icon: IconName; value: string }[] = [];
  // Only show a measurement after the user has left its wheel. The ordered
  // list also handles Back, omitted steps and custom development previews.
  for (const { id } of flow.steps) {
    if (id === flow.step) break;
    if (id === 'height')
      details.push({
        icon: 'straighten',
        value: heightReading(flow.heightMm, flow.heightUnit).label,
      });
    if (id === 'currentWeight')
      details.push({
        icon: 'monitor_weight',
        value: weightReading(flow.weightKg, flow.weightUnit).label,
      });
    if (id === 'activityLevel') {
      const choice = activityChoices.find(
        (item) => item.label === flow.activityLevel,
      );
      if (choice) details.push({ icon: choice.icon, value: choice.label });
    }
  }
  if (flow.step === 'units') {
    const units = displayedUnits(flow.units);
    details.push({
      icon: 'square_foot',
      value: [units.weight, units.height, units.distance].join(' · '),
    });
  }
  return details;
}

// Short screens have room for one line of help between the keyboard and
// the editor. Keep the sample warning, including any local draft notice.
function compactNotice(flow: ScreenFlow) {
  if (flow.notice !== flow.current.notice) return flow.notice;
  switch (flow.step) {
    case 'username':
      return `Preview · ${usernameMin}–${usernameMax} chars, letter first`;
    case 'password':
    case 'newPassword':
      return `Sample only · ${passwordMin}–${passwordMax} characters`;
    case 'sex':
    case 'activityLevel':
    case 'goal':
      return 'Preview. No data saved.';
    default:
      return flow.notice;
  }
}

function contentFor(flow: ScreenFlow) {
  switch (flow.step) {
    case 'email':
    case 'loginEmail':
    case 'loginPassword':
      return emailStep(flow.email, flow.showEmailError);
    case 'resetEmail':
      return emailStep(flow.recoveryEmail, flow.showRecoveryError);
    case 'resetCode':
      return otpStep(flow.recoveryEmail, flow.code);
    case 'code':
      return otpStep(flow.email, flow.code);
    case 'newPassword':
    case 'password':
      return passwordStep(
        flow.password,
        flow.passwordVisible,
        flow.togglePassword,
        flow.passwordError,
      );
    case 'username':
      return usernameStep(flow.username, flow.usernameError);
    case 'fullName':
      return fullNameStep(flow.fullName, flow.fullNameError);
    case 'mobileNumber':
      return mobileNumberStep(flow.mobileNumber, flow.mobileError);
    case 'dateOfBirth':
      return {
        description: '',
        picker: (
          <DateWheel
            date={flow.birthDate}
            firstYear={firstYear}
            maxDate={flow.today}
            onSelect={flow.selectDatePart}
          />
        ),
      };
    case 'sex':
      return {
        description: '',
        picker: <SexStep value={flow.sex} onSelect={flow.selectSex} />,
      };
    case 'units':
      return {
        description: '',
        picker: <UnitsStep value={flow.units} onSelect={flow.selectUnits} />,
      };
    case 'height':
      return {
        description: '',
        picker: (
          <HeightWheel
            valueMm={flow.heightMm}
            unit={flow.heightUnit}
            onSelect={flow.selectHeightPart}
            onUnitChange={flow.selectHeightUnit}
          />
        ),
      };
    case 'currentWeight':
      return {
        description: '',
        picker: (
          <WeightWheel
            valueKg={flow.weightKg}
            unit={flow.weightUnit}
            onSelect={flow.selectWeightPart}
            onUnitChange={flow.selectWeightUnit}
          />
        ),
      };
    case 'activityLevel':
      return {
        description: '',
        picker: (
          <ActivityLevelStep
            value={flow.activityLevel}
            onSelect={flow.selectActivityLevel}
          />
        ),
      };
    case 'goal':
      return {
        description: '',
        picker: <GoalStep value={flow.goal} onSelect={flow.selectGoal} />,
      };
    case 'setupProgress':
      return { description: '' };
  }
}

export function OnboardingScreen({
  onExit,
  onHome = onExit,
  mode = 'signup',
  preview,
}: {
  onExit: () => void;
  onHome?: () => void;
  mode?: EntryMode;
  preview?: FlowPreview;
}) {
  const { input, loginPasswordInput, ...flow } = useOnboarding(
    onExit,
    onHome,
    mode,
    preview,
  );
  const loginPassword = flow.step === 'loginPassword';
  const { height, fontScale } = useWindowDimensions();
  const compact = height < 680 * fontScale;
  const content = contentFor(flow);
  const short = height < 600 * fontScale;
  const foldHelp =
    short &&
    (flow.step === 'password' ||
      flow.step === 'newPassword' ||
      flow.step === 'username' ||
      flow.step === 'mobileNumber');
  const Field = flow.step === 'mobileNumber' ? MobileNumberField : TextField;
  // A third line between the fields can push the active email above the keyboard viewport.
  const compactLogin = compact && loginPassword;
  const loginError =
    compactLogin && 'field' in content ? content.field.error : undefined;
  const notice = compactLogin
    ? (loginError ?? 'Preview. Test password only.')
    : mode === 'guest' && flow.step === 'goal' && flow.goalOptional
      ? 'Optional. No data saved.'
      : short
        ? compactNotice(flow)
        : flow.notice;
  const review = flow.step === 'setupProgress';
  const pickerList =
    flow.step === 'sex' ||
    flow.step === 'units' ||
    flow.step === 'activityLevel' ||
    flow.step === 'goal';
  return (
    <OnboardingSheet
      title={
        short && flow.step === 'username' ? 'Username' : flow.current.title
      }
      description={foldHelp ? '' : content.description}
      progress={flow.progress}
      compact={compact}
      immersive={review}
      profile={
        review ? (
          <SetupProgressStep
            checked={flow.checkedSteps}
            total={flow.totalSteps}
            title={flow.current.title}
          />
        ) : flow.showProfile ? (
          <ProfilePreview
            inline={compact && 'field' in content}
            aboveList={pickerList}
            username={flow.username.trim()}
            name={flow.fullName.trim()}
            age={
              flow.birthDateChosen || flow.step === 'dateOfBirth'
                ? ageInYears(flow.birthDate, flow.today)
                : null
            }
            sex={flow.sex}
            details={profileDetails(flow)}
          />
        ) : null
      }
      contentOpacity={flow.opacity}
      onBack={flow.goBack}
      headerAction={
        loginPassword ? (
          <Button
            variant="quiet"
            title="Forgot password?"
            onPress={flow.forgotPassword}
          />
        ) : flow.skipSetup ? (
          <Button
            variant="quiet"
            title="Skip Setup"
            accessibilityHint="Opens Home without completing the remaining steps."
            onPress={flow.skipSetup}
          />
        ) : preview && (flow.setup || review) ? (
          compact && 'field' in content ? (
            <IconButton
              name="more_horiz"
              accessibilityLabel="Exit preview"
              onPress={onExit}
            />
          ) : (
            <Button variant="quiet" title="Exit preview" onPress={onExit} />
          )
        ) : undefined
      }
      notice={
        preview?.saveFailed
          ? 'Draft save failed. Retry in preview settings.'
          : flow.feedback || notice
      }
      picker={'picker' in content ? content.picker : undefined}
      pickerListKey={pickerList ? flow.step : undefined}
      secondaryAction={
        flow.step === 'code' ? (
          <Button title="Resend code" variant="quiet" onPress={flow.resend} />
        ) : undefined
      }
      footer={
        <Button
          variant="primary"
          expand
          title={
            loginPassword
              ? 'Log In'
              : review || flow.directFinish
                ? flow.clearFailed
                  ? 'Retry'
                  : 'Go to Home'
                : flow.step === 'newPassword'
                  ? 'Reset password'
                  : 'Continue'
          }
          disabled={!flow.canProceed}
          loading={flow.finishing}
          onPress={flow.proceed}
        />
      }
    >
      {'field' in content ? (
        <Field
          key={flow.fieldKey}
          {...previewInput}
          {...content.field}
          error={compactLogin ? undefined : content.field.error}
          accessibilityHint={
            loginError ?? (foldHelp ? content.description : undefined)
          }
          autoFocus={!loginPassword}
          returnKeyType={
            flow.step === 'newPassword' ? 'done' : content.field.returnKeyType
          }
          ref={input}
          onBlur={flow.onBlur}
          onChangeText={flow.updateValue}
          onSubmitEditing={flow.submitField}
        />
      ) : null}
      {loginPassword ? (
        <TextField
          key="login-password"
          {...previewInput}
          {...passwordStep(
            flow.password,
            flow.passwordVisible,
            flow.togglePassword,
          ).field}
          ref={loginPasswordInput}
          autoFocus
          returnKeyType="done"
          onChangeText={flow.updateLoginPassword}
          onBlur={flow.onBlur}
          onSubmitEditing={flow.proceed}
        />
      ) : null}
    </OnboardingSheet>
  );
}
