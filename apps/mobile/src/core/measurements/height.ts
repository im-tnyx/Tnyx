import { measurementParts, type MeasurementPart } from './parts';

export type HeightUnit = 'cm' | 'ft/in';

export const minMm = 1000;
export const maxMm = 2500;
const mmPerInch = 25.4;
const minInches = Math.round(minMm / mmPerInch);
const maxInches = Math.round(maxMm / mmPerInch);

// One millimeter is one step of the decimal cm wheel. Round total inches
// before splitting into feet and inches so the second wheel never shows 12.
export function heightReading(mm: number, unit: HeightUnit) {
  const metric = unit === 'cm';
  const divisor = metric ? 10 : 12;
  const min = metric ? minMm : minInches;
  const max = metric ? maxMm : maxInches;
  const total = metric ? mm : Math.round(mm / mmPerInch);
  const parts = measurementParts(total, min, max, divisor);
  return {
    unit,
    ...parts,
    label: metric ? `${mm / 10} cm` : `${parts.major} ft ${parts.minor} in`,
  };
}

export function changeHeight(
  mm: number,
  unit: HeightUnit,
  part: MeasurementPart,
  value: number,
) {
  const current = heightReading(mm, unit);
  // Confirming the rounded display after a unit switch keeps the original draft.
  if (current[part] === value) return mm;
  const major = part === 'major' ? value : current.major;
  const minor = part === 'minor' ? value : current.minor;
  if (unit === 'cm') return Math.min(maxMm, major * 10 + minor);
  // Changing feet can shorten the inches wheel. Convert the visible pair.
  const inches = Math.min(maxInches, Math.max(minInches, major * 12 + minor));
  return Math.max(minMm, Math.round(inches * mmPerInch));
}
