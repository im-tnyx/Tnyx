import type { SetupFlow } from './flowEngine';
import { isSetupStep, stepRegistry, type SetupId } from './stepRegistry';

const signup = [
  {
    id: 'email',
    title: 'Enter your email',
    notice: 'Preview only. No email will be sent.',
  },
  {
    id: 'code',
    title: 'Enter 6-digit code',
    notice: 'Preview only. No code was sent.',
  },
  {
    id: 'password',
    title: 'Create a password',
    notice: 'Preview only. Use a sample password.',
  },
] as const;

// Login and recovery have no setup progress. Only Forgot password opens recovery.
const login = [
  {
    id: 'loginEmail',
    title: 'Enter your email',
    notice: 'Preview only. Use a sample email.',
  },
  {
    id: 'loginPassword',
    title: 'Enter your password',
    notice: 'Preview only. Use a sample password.',
  },
  {
    id: 'resetEmail',
    title: 'Confirm your email',
    notice: 'Preview only. No email will be sent.',
  },
  {
    id: 'resetCode',
    title: 'Enter 6-digit code',
    notice: 'Preview only. No code was sent.',
  },
  {
    id: 'newPassword',
    title: 'Create a new password',
    notice: 'Preview only. Use a sample password.',
  },
] as const;

// A result of reviewing the answers, outside the question count.
const setupProgress = {
  id: 'setupProgress',
  title: 'Congratulations!',
  notice: 'Preview only. No account created.',
} as const;

export type Step =
  | typeof setupProgress.id
  | SetupId
  | (typeof signup)[number]['id']
  | (typeof login)[number]['id'];

export function usesKeyboard(step: Step) {
  return isSetupStep(step)
    ? stepRegistry[step].keyboard
    : step !== 'setupProgress';
}

export function stepPosition(id: Step, flow: SetupFlow, includeSignup = false) {
  const loginIndex = login.findIndex((item) => item.id === id);
  if (flow.kind === 'registered' && loginIndex >= 0) {
    return {
      current: login[loginIndex]!,
      progress: null,
      previous: login[loginIndex - 1]?.id,
      next: id === 'loginPassword' ? undefined : login[loginIndex + 1]?.id,
    };
  }
  const prefix = includeSignup && flow.kind === 'registered' ? signup : [];
  const plan = [
    ...prefix,
    ...flow.steps,
    ...(flow.showCelebration ? [setupProgress] : []),
  ];
  const index = plan.findIndex((step) => step.id === id);
  const current = plan[index];
  if (!current) throw new Error('Step is outside the current onboarding flow.');
  return {
    progress:
      flow.showProgress && isSetupStep(id)
        ? (100 * (index + 1 - prefix.length)) / flow.steps.length
        : null,
    current,
    previous: plan[index - 1]?.id,
    next: plan[index + 1]?.id,
  };
}
