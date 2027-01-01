import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AccessibilityInfo,
  Animated,
  BackHandler,
  Keyboard,
  useAnimatedValue,
  type TextInputInstance,
} from 'react-native';
import { useFocusEffect } from 'expo-router';
import { useReducedMotion } from 'react-native-reanimated';
import {
  changeHeight,
  changeWeight,
  type MeasurementPart,
} from '../../core/measurements';
import { foundation } from '../../core/theme';
import {
  changeBirthDate,
  localToday,
  sampleDate,
  type BirthDate,
} from './birthDate';
import { buildFlow, profileProvides } from './flowEngine';
import { stepPosition, usesKeyboard, type Step } from './onboardingPlan';
import { isSetupStep, type SetupId } from './stepRegistry';
import type { ActivityLevel, Goal, SexChoice } from './setupChoices';
import {
  furthestVisited,
  setupValidation,
  startPreview,
  type Checkpoint,
  type PreviewSession,
  type SetupDraft,
} from './setupDraft';
import {
  changeUnits,
  displayedUnits,
  type UnitChange,
  type UnitPreferences,
} from './units';
import {
  codeLength,
  isValidEmail,
  normalizeCode,
  normalizeMobileNumber,
  lowercaseUsername,
  validatePassword,
} from './validation';

// Retain the login address when Password appears. Never reuse a password editor.
function editorKey(step: Step) {
  if (step === 'loginPassword') return 'loginEmail';
  if (step === 'resetCode') return 'resetEmail';
  return step === 'code' ? 'email' : step;
}

export type EntryMode = 'signup' | 'login' | 'guest';

function stepNotice(step: Step, notice: string, remember: boolean) {
  if (remember && step === 'setupProgress')
    return 'Opening Home clears this sample draft.';
  if (!remember || !isSetupStep(step) || step === 'mobileNumber') return notice;
  return 'Sample data only. Local draft on.';
}

export type FlowPreview = {
  session: PreviewSession;
  onCheckpoint?: (checkpoint: Checkpoint) => void;
  clearDraft?: () => Promise<boolean>;
  saveFailed?: boolean;
};

export function useOnboarding(
  onExit: () => void,
  onHome: () => void,
  mode: EntryMode,
  sample?: FlowPreview,
) {
  // Guest is always temporary, independent of the launcher's registered draft.
  const guest = mode === 'guest';
  const preview = guest ? undefined : sample;
  const [session] = useState(
    () =>
      preview?.session ??
      startPreview(
        'New',
        guest ? 'guest' : mode === 'login' ? 'loginEmail' : 'email',
      ),
  );
  const { profile, start } = session;
  const flow = useMemo(
    () => buildFlow(guest ? 'guest' : 'registered', profile),
    [guest, profile],
  );
  const { steps } = flow;
  const includeSignup = start === 'email';
  const [step, setStep] = useState<Step>(start);
  const [furthest, setFurthest] = useState(() =>
    steps.some(({ id }) => id === session.furthest)
      ? session.furthest
      : steps[0]?.id,
  );
  const [recoveryEmail, setRecoveryEmail] = useState('');
  const loginPasswordInput = useRef<TextInputInstance>(null);
  const [email, setEmail] = useState('');
  const [touched, setTouched] = useState(false);
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [passwordVisible, setPasswordVisible] = useState(false);
  const [today] = useState(() => localToday());
  const [mobileNumber, setMobileNumber] = useState('');
  const [draft, setDraft] = useState(session.draft);
  const {
    username,
    fullName,
    birthDate,
    sex,
    units,
    heightMm,
    weightKg,
    activityLevel,
    goal,
  } = draft;
  function updateDraft(patch: Partial<SetupDraft>) {
    setDraft((current) => ({ ...current, ...patch }));
  }

  const onCheckpoint = preview?.onCheckpoint;
  const remember = !!onCheckpoint;
  useEffect(() => {
    if (
      onCheckpoint &&
      furthest &&
      (isSetupStep(step) || step === 'setupProgress')
    ) {
      onCheckpoint({ profile, furthest, draft });
    }
  }, [draft, furthest, onCheckpoint, profile, step]);

  const { height: heightUnit, weight: weightUnit } = displayedUnits(units);
  const [feedback, setFeedback] = useState('');
  const [finishing, setFinishing] = useState(false);
  const [clearFailed, setClearFailed] = useState(false);
  const input = useRef<TextInputInstance>(null);
  const changing = useRef(false);
  const active = useRef(true);
  const opacity = useAnimatedValue(1);
  const reducedMotion = useReducedMotion();
  const {
    current,
    progress,
    previous: previousStep,
    next: nextStep,
  } = stepPosition(step, flow, includeSignup);
  const setup = isSetupStep(step);
  const directFinish = setup && !nextStep;
  const canSkip = setup && flow.allowSkip;
  const notice =
    remember && directFinish
      ? 'Opening Home clears this sample draft.'
      : stepNotice(step, current.notice, remember);
  const validEmail = isValidEmail(email);
  const validRecoveryEmail = isValidEmail(recoveryEmail);
  const passwordValidation = validatePassword(password, touched);
  const {
    valid,
    username: usernameValidation,
    fullName: fullNameValidation,
    mobile: mobileValidation,
  } = setupValidation(draft, mobileNumber, today, touched, flow.goalOptional);
  const checkedSteps =
    step === 'setupProgress' ? steps.filter(({ id }) => valid[id]).length : 0;
  const canProceed = setup
    ? valid[step]
    : {
        setupProgress: true,
        loginEmail: validEmail,
        loginPassword: validEmail && password.length > 0,
        resetEmail: validRecoveryEmail,
        resetCode: code.length === codeLength,
        newPassword: passwordValidation.valid,
        email: validEmail,
        code: code.length === codeLength,
        password: passwordValidation.valid,
      }[step];

  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      opacity.stopAnimation();
    };
  }, [opacity]);

  const changeStep = useCallback(
    (next: Step) => {
      if (changing.current) return;
      changing.current = true;
      if (usesKeyboard(step) && !usesKeyboard(next)) Keyboard.dismiss();
      function swap() {
        setCode('');
        setPassword('');
        setPasswordVisible(false);
        setFeedback('');
        setClearFailed(false);
        setTouched(false);
        if (isSetupStep(next)) {
          setFurthest((saved) => furthestVisited(steps, saved, next));
        }
        setStep(next);
        if (next !== 'loginPassword' && editorKey(step) === editorKey(next))
          input.current?.focus();
        changing.current = false;
        const target = stepPosition(next, flow, includeSignup).current;
        AccessibilityInfo.announceForAccessibility(
          `${target.title}. ${stepNotice(next, target.notice, remember)}`,
        );
      }
      if (reducedMotion) {
        swap();
        return;
      }
      Animated.timing(opacity, {
        toValue: 0,
        duration: foundation.motion.stepExit,
        useNativeDriver: true,
      }).start(({ finished }) => {
        if (!active.current || !finished) {
          changing.current = false;
          return;
        }
        swap();
        Animated.timing(opacity, {
          toValue: 1,
          duration: foundation.motion.stepEnter,
          useNativeDriver: true,
        }).start();
      });
    },
    [flow, includeSignup, opacity, reducedMotion, remember, step, steps],
  );

  const isPreviewRun = !!preview;
  useFocusEffect(
    useCallback(() => {
      if (!previousStep && !isPreviewRun && !guest) return;
      const back = BackHandler.addEventListener('hardwareBackPress', () => {
        if (previousStep) changeStep(previousStep);
        else if (!changing.current) onExit();
        return true;
      });
      return () => back.remove();
    }, [changeStep, guest, isPreviewRun, onExit, previousStep]),
  );

  function goBack() {
    if (changing.current) return;
    if (previousStep) changeStep(previousStep);
    else onExit();
  }

  async function finish() {
    if (changing.current || !active.current) return;
    changing.current = true;
    if (usesKeyboard(step)) Keyboard.dismiss();
    if (preview?.clearDraft) {
      setFinishing(true);
      setFeedback('Clearing the sample draft…');
      const cleared = await preview.clearDraft();
      if (!active.current) return;
      if (!cleared) {
        changing.current = false;
        setFinishing(false);
        setClearFailed(true);
        setFeedback('Could not clear the sample draft. Please retry.');
        return;
      }
    }
    onHome();
  }

  function proceed() {
    if (changing.current) return;
    if (!canProceed) {
      setTouched(true);
      return;
    }
    if (step === 'loginPassword' || step === 'newPassword') {
      Keyboard.dismiss();
      setPassword('');
      setPasswordVisible(false);
      setFeedback(
        step === 'loginPassword'
          ? 'Preview only. No login was attempted.'
          : 'Preview only. No password was changed.',
      );
      return;
    }
    if (step === 'username')
      updateDraft({ username: usernameValidation.value });
    if (step === 'fullName')
      updateDraft({ fullName: fullNameValidation.value });
    if (nextStep === 'setupProgress' || !nextStep) {
      const missing = steps.find(({ id }) => !valid[id]);
      if (missing) return changeStep(missing.id);
    }
    if (nextStep) return changeStep(nextStep);
    void finish();
  }

  function selectDatePart(part: keyof BirthDate, value: number) {
    if (changing.current || step !== 'dateOfBirth') return;
    setFeedback('');
    setDraft((previous) => ({
      ...previous,
      birthDate: changeBirthDate(
        previous.birthDate ?? sampleDate,
        part,
        value,
        today,
      ),
    }));
  }

  function selectSex(value: SexChoice) {
    if (changing.current || step !== 'sex') return;
    setFeedback('');
    updateDraft({ sex: value });
  }

  function updateUnits(change: UnitChange) {
    setDraft((previous) => ({
      ...previous,
      units: changeUnits(previous.units, change),
    }));
  }

  function selectUnits(change: UnitChange) {
    if (changing.current || step !== 'units') return;
    setFeedback('');
    updateUnits(change);
  }

  function selectHeightUnit(height: UnitPreferences['height']) {
    if (changing.current || step !== 'height') return;
    setFeedback('');
    updateUnits({ height });
  }

  function selectHeightPart(part: MeasurementPart, value: number) {
    if (changing.current || step !== 'height') return;
    setFeedback('');
    setDraft((previous) => ({
      ...previous,
      heightMm: changeHeight(previous.heightMm, heightUnit, part, value),
    }));
  }

  function selectWeightUnit(weight: UnitPreferences['weight']) {
    if (changing.current || step !== 'currentWeight') return;
    setFeedback('');
    updateUnits({ weight });
  }

  function selectWeightPart(part: MeasurementPart, value: number) {
    if (changing.current || step !== 'currentWeight') return;
    setFeedback('');
    setDraft((previous) => ({
      ...previous,
      weightKg: changeWeight(previous.weightKg, weightUnit, part, value),
    }));
  }

  function selectActivityLevel(value: ActivityLevel) {
    if (changing.current || step !== 'activityLevel') return;
    setFeedback('');
    updateDraft({ activityLevel: value });
  }

  function selectGoal(value: Goal) {
    if (changing.current || step !== 'goal') return;
    setFeedback('');
    updateDraft({ goal: value });
  }

  function forgotPassword() {
    if (changing.current || step !== 'loginPassword') return;
    setRecoveryEmail(email);
    changeStep('resetEmail');
  }

  function updateLoginPassword(value: string) {
    if (changing.current || step !== 'loginPassword') return;
    setFeedback('');
    setPassword(value);
  }

  function updateValue(value: string) {
    if (changing.current) return;
    setFeedback('');
    if (step === 'fullName') updateDraft({ fullName: value });
    else if (step === 'mobileNumber')
      setMobileNumber(normalizeMobileNumber(value));
    else if (step === 'username')
      updateDraft({ username: lowercaseUsername(value) });
    else if (step === 'password' || step === 'newPassword') setPassword(value);
    else if (step === 'code' || step === 'resetCode')
      setCode(normalizeCode(value));
    else if (step === 'resetEmail') setRecoveryEmail(value);
    else if (
      step === 'email' ||
      step === 'loginEmail' ||
      step === 'loginPassword'
    ) {
      if (step === 'loginPassword' && value !== email) {
        setPassword('');
        setPasswordVisible(false);
      }
      setEmail(value);
    }
  }

  // A retained sample can include answers from a previous configuration.
  // Never surface removed account fields as part of the current preview.
  function includes(id: SetupId) {
    return profileProvides(profile, id) || steps.some((item) => item.id === id);
  }

  return {
    step,
    current,
    setup,
    directFinish,
    skipSetup: canSkip ? () => void finish() : undefined,
    showProfile: setup && flow.showProfilePreview,
    goalOptional: flow.goalOptional,
    steps,
    notice,
    progress,
    checkedSteps,
    totalSteps: steps.length,
    finishing,
    clearFailed,
    username: includes('username') ? username : '',
    usernameError: usernameValidation.error,
    fullName: includes('fullName') ? fullName : '',
    fullNameError: fullNameValidation.error,
    mobileNumber,
    mobileError: mobileValidation.error,
    today,
    birthDate: birthDate ?? sampleDate,
    birthDateChosen: includes('dateOfBirth') && birthDate !== null,
    selectDatePart,
    sex: includes('sex') ? sex : null,
    selectSex,
    units,
    selectUnits,
    heightMm,
    heightUnit,
    selectHeightUnit,
    selectHeightPart,
    weightKg,
    weightUnit,
    selectWeightUnit,
    selectWeightPart,
    activityLevel,
    selectActivityLevel,
    goal,
    selectGoal,
    loginPasswordInput,
    updateLoginPassword,
    forgotPassword,
    recoveryEmail,
    showRecoveryError: touched && !!recoveryEmail.trim() && !validRecoveryEmail,
    email,
    code,
    password,
    passwordVisible,
    togglePassword: () => setPasswordVisible((visible) => !visible),
    passwordError: passwordValidation.error,
    feedback,
    input,
    fieldKey: editorKey(step),
    opacity,
    canProceed,
    showEmailError: touched && email.trim().length > 0 && !validEmail,
    submitField:
      step === 'loginPassword'
        ? () => {
            if (validEmail) loginPasswordInput.current?.focus();
            else setTouched(true);
          }
        : proceed,
    goBack,
    proceed,
    updateValue,
    onBlur: () => {
      if (step === 'username')
        updateDraft({ username: usernameValidation.value });
      if (step === 'fullName')
        updateDraft({ fullName: fullNameValidation.value });
      setTouched(true);
      setPasswordVisible(false);
    },
    resend: () => setFeedback('Resend unavailable in preview.'),
  };
}
