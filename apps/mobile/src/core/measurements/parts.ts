export type MeasurementPart = 'major' | 'minor';

// Use whole ticks (tenths or total inches) so a bound can shorten the last column.
export function measurementParts(
  total: number,
  min: number,
  max: number,
  divisor: 10 | 12,
) {
  const major = Math.floor(total / divisor);
  const start = major * divisor;
  return {
    major,
    minor: total % divisor,
    majorMin: Math.floor(min / divisor),
    majorMax: Math.floor(max / divisor),
    minorMin: Math.max(0, min - start),
    minorMax: Math.min(divisor - 1, max - start),
  };
}
