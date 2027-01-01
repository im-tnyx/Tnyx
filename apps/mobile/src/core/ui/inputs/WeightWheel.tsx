import { weightReading, type WeightUnit } from '../../measurements';
import { MeasurementWheel, type MeasurementProps } from './MeasurementWheel';

export function WeightWheel({
  valueKg,
  unit,
  onSelect,
  onUnitChange,
}: MeasurementProps<WeightUnit> & { valueKg: number }) {
  const metric = unit === 'kg';
  return (
    <MeasurementWheel
      reading={weightReading(valueKg, unit)}
      onSelect={onSelect}
      onUnitChange={onUnitChange}
      format="decimal"
      units={['kg', 'lb']}
      labels={{
        major: metric ? 'Kilograms' : 'Pounds',
        minor: metric ? 'Tenths of a kilogram' : 'Tenths of a pound',
        unit: 'Weight unit',
      }}
    />
  );
}
