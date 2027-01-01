import { View } from 'react-native';
import { useTheme } from '../../../core/theme';
import { ChoiceCard } from '../../../core/ui';
import { goals, type Goal } from '../setupChoices';
export type { Goal } from '../setupChoices';

export function GoalStep({
  value,
  onSelect,
}: {
  value: Goal | null;
  onSelect: (goal: Goal) => void;
}) {
  const { components } = useTheme();
  return (
    <View
      accessibilityRole="radiogroup"
      accessibilityLabel="Weight goal"
      style={{ gap: components.choice.gap }}
    >
      {goals.map(({ label, icon, description }) => (
        <ChoiceCard
          key={label}
          title={label}
          icon={icon}
          subtitle={description}
          selected={value === label}
          onPress={() => onSelect(label)}
        />
      ))}
    </View>
  );
}
