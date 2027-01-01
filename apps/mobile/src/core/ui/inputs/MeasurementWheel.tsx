import { useMemo } from 'react';
import type { MeasurementPart } from '../../measurements';
import type { measurementParts } from '../../measurements/parts';
import { WheelPicker } from './WheelPicker';

export type MeasurementProps<Unit extends string> = {
  unit: Unit;
  onSelect: (part: MeasurementPart, value: number) => void;
  onUnitChange: (unit: Unit) => void;
};

function useNumbers(min: number, max: number, suffix: string) {
  return useMemo(
    () =>
      Array.from({ length: max - min + 1 }, (_, i) => `${min + i}${suffix}`),
    [min, max, suffix],
  );
}

export function MeasurementWheel<Unit extends string>({
  reading,
  onSelect,
  onUnitChange,
  units,
  labels,
  format,
}: Omit<MeasurementProps<Unit>, 'unit'> & {
  reading: ReturnType<typeof measurementParts> & { unit: Unit };
  units: readonly [Unit, Unit];
  labels: { major: string; minor: string; unit: string };
  format: 'decimal' | 'feetInches';
}) {
  const { unit, major, minor, majorMin, majorMax, minorMin, minorMax } =
    reading;
  const decimal = format === 'decimal';
  const whole = useNumbers(majorMin, majorMax, decimal ? '' : '′');
  const fraction = useNumbers(minorMin, minorMax, decimal ? '' : '″');

  return (
    <WheelPicker
      columns={[
        {
          // Only reset numeric offsets when the scale changes. The unit
          // column must keep its scroll gesture across a conversion.
          id: `major-${unit}-${majorMin}`,
          label: labels.major,
          items: whole,
          index: major - majorMin,
          onSelect: (i) => onSelect('major', i + majorMin),
        },
        {
          id: `minor-${unit}-${minorMin}`,
          separatorBefore: decimal ? 'decimal' : undefined,
          label: labels.minor,
          items: fraction,
          index: minor - minorMin,
          onSelect: (i) => onSelect('minor', i + minorMin),
        },
        {
          id: 'unit',
          separatorBefore: 'divider',
          label: labels.unit,
          items: units,
          index: units.indexOf(unit),
          onSelect: (i) => onUnitChange(units[i]!),
        },
      ]}
    />
  );
}
