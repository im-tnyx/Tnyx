import type { HeightUnit, WeightUnit } from '../../core/measurements';

export type UnitPreferences = {
  weight: WeightUnit;
  height: HeightUnit;
  distance: 'km' | 'miles';
};

const presets = {
  Metric: { weight: 'kg', height: 'cm', distance: 'km' },
  Imperial: { weight: 'lb', height: 'ft/in', distance: 'miles' },
} as const;

export type UnitSystem = keyof typeof presets | 'Custom';
export type UnitChange = UnitSystem | Partial<UnitPreferences>;

export type UnitDraft =
  | { system: keyof typeof presets; custom: UnitPreferences | null }
  | { system: 'Custom'; custom: UnitPreferences };

export function displayedUnits(draft: UnitDraft): UnitPreferences {
  return draft.system === 'Custom' ? draft.custom : presets[draft.system];
}

function sameUnits(a: UnitPreferences, b: UnitPreferences) {
  return (
    a.weight === b.weight && a.height === b.height && a.distance === b.distance
  );
}

// A preset can be tried without losing the user's last mixed selection.
export function changeUnits(draft: UnitDraft, change: UnitChange): UnitDraft {
  if (change === 'Custom') {
    return { system: change, custom: draft.custom ?? displayedUnits(draft) };
  }
  if (typeof change === 'string') {
    return { system: change, custom: draft.custom };
  }
  const current = displayedUnits(draft);
  const next = { ...current, ...change };
  if (sameUnits(next, current)) return draft;
  for (const system of ['Metric', 'Imperial'] as const) {
    if (sameUnits(next, presets[system])) {
      return { system, custom: draft.custom };
    }
  }
  return { system: 'Custom', custom: next };
}
