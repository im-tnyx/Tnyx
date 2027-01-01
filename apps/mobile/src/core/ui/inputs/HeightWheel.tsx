import { heightReading, type HeightUnit } from '../../measurements';
import { MeasurementWheel, type MeasurementProps } from './MeasurementWheel';

export function HeightWheel({
  valueMm,
  unit,
  onSelect,
  onUnitChange,
}: MeasurementProps<HeightUnit> & { valueMm: number }) {
  const metric = unit === 'cm';
  return (
    <MeasurementWheel
      reading={heightReading(valueMm, unit)}
      onSelect={onSelect}
      onUnitChange={onUnitChange}
      format={metric ? 'decimal' : 'feetInches'}
      units={['cm', 'ft/in']}
      labels={{
        major: metric ? 'Centimeters' : 'Feet',
        minor: metric ? 'Tenths of a centimeter' : 'Inches',
        unit: 'Height unit',
      }}
    />
  );
}
