import { measurementParts, type MeasurementPart } from './parts';

export type WeightUnit = 'kg' | 'lb';

export const minKg = 30;
export const maxKg = 200;
const kgPerUnit = { kg: 1, lb: 0.45359237 };

export function weightReading(kg: number, unit: WeightUnit) {
  const tenths = (value: number) => Math.round((value * 10) / kgPerUnit[unit]);
  const total = tenths(kg);
  return {
    unit,
    ...measurementParts(total, tenths(minKg), tenths(maxKg), 10),
    label: `${total / 10} ${unit}`,
  };
}

export function changeWeight(
  kg: number,
  unit: WeightUnit,
  part: MeasurementPart,
  value: number,
) {
  const current = weightReading(kg, unit);
  // Confirming a rounded display must not change the underlying measurement.
  if (current[part] === value) return kg;
  const major = part === 'major' ? value : current.major;
  const minor = part === 'minor' ? value : current.minor;
  const nextKg = ((major * 10 + minor) / 10) * kgPerUnit[unit];
  return Math.min(maxKg, Math.max(minKg, nextKg));
}
