import { View, useWindowDimensions } from 'react-native';
import { foundation, useTheme } from '../../../core/theme';
import { ChoiceCard } from '../../../core/ui';
import { sexChoices, type SexChoice } from '../setupChoices';
export type { SexChoice } from '../setupChoices';

export function SexStep({
  value,
  onSelect,
}: {
  value: SexChoice | null;
  onSelect: (choice: SexChoice) => void;
}) {
  const { width, fontScale } = useWindowDimensions();
  const { components } = useTheme();
  const { space, contentMax } = foundation;
  const available = Math.min(contentMax, width - 2 * space.large);
  const tileWidth =
    (available - (sexChoices.length - 1) * space.small) / sexChoices.length;
  const horizontal =
    tileWidth >= 2 * space.inset + 68 * Math.max(1, fontScale) &&
    fontScale <= 1.3;
  return (
    <View
      accessibilityRole="radiogroup"
      accessibilityLabel="Sex"
      style={{
        flexDirection: horizontal ? 'row' : 'column',
        gap: horizontal ? space.small : components.choice.gap,
      }}
    >
      {sexChoices.map(({ label, icon }) => (
        <ChoiceCard
          key={label}
          title={label}
          icon={icon}
          selected={value === label}
          tile={horizontal}
          onPress={() => onSelect(label)}
        />
      ))}
    </View>
  );
}
