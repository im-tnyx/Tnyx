import { View } from 'react-native';
import { foundation } from '../../../core/theme';
import { SegmentedControl } from '../../../core/ui';
import {
  displayedUnits,
  type UnitDraft,
  type UnitChange,
  type UnitSystem,
} from '../units';

export function UnitsStep({
  value,
  onSelect,
}: {
  value: UnitDraft;
  onSelect: (change: UnitChange) => void;
}) {
  const units = displayedUnits(value);
  return (
    <View style={{ gap: foundation.space.small }}>
      <SegmentedControl<UnitSystem>
        fullWidth
        label="Unit system"
        value={value.system}
        options={[
          { value: 'Metric' },
          { value: 'Imperial' },
          { value: 'Custom' },
        ]}
        onSelect={onSelect}
      />
      <View>
        <SegmentedControl
          label="Weight"
          value={units.weight}
          options={[
            { value: 'kg', spoken: 'kilograms' },
            { value: 'lb', spoken: 'pounds' },
          ]}
          onSelect={(weight) => onSelect({ weight })}
        />
        <SegmentedControl
          label="Height"
          value={units.height}
          options={[
            { value: 'cm', spoken: 'centimeters' },
            { value: 'ft/in', spoken: 'feet and inches' },
          ]}
          onSelect={(height) => onSelect({ height })}
        />
        <SegmentedControl
          label="Distance"
          value={units.distance}
          options={[
            { value: 'km', spoken: 'kilometers' },
            { value: 'miles', spoken: 'miles' },
          ]}
          onSelect={(distance) => onSelect({ distance })}
        />
      </View>
    </View>
  );
}
