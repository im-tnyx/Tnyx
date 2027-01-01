import { onboardingConfig, type FlowKind } from './onboardingConfig';
import {
  isSetupStep,
  setupStep,
  stepRegistry,
  type SetupId,
} from './stepRegistry';

// These are development scenarios, never identity or verification signals.
export type SampleProfile = 'New' | 'Username' | 'Mobile' | 'Both' | 'Ready';

export function profileProvides(profile: SampleProfile, id: SetupId) {
  if (profile === 'Ready') return stepRegistry[id].group === 'account';
  if (id === 'username') return profile === 'Username' || profile === 'Both';
  if (id === 'mobileNumber') return profile === 'Mobile' || profile === 'Both';
  return false;
}

export function buildFlow(kind: FlowKind, profile: SampleProfile = 'New') {
  const config = onboardingConfig[kind];
  const ids = config.steps;
  if (new Set(ids).size !== ids.length)
    throw new Error('Duplicate onboarding step.');
  const steps = ids
    .filter((id) => {
      if (!isSetupStep(id)) throw new Error('Unknown onboarding step.');
      if (kind === 'guest') {
        if (stepRegistry[id].group !== 'fitness')
          throw new Error('Guest setup cannot request account fields.');
        return true;
      }
      return !profileProvides(profile, id);
    })
    .map(setupStep);
  return {
    ...config,
    kind,
    steps,
    showCelebration: config.showCelebration && steps.length > 0,
  };
}

export type SetupFlow = ReturnType<typeof buildFlow>;
