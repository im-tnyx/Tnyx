import { View } from 'react-native';
import { useTheme } from '../../../core/theme';
import { ChoiceCard } from '../../../core/ui';
import { activityChoices, type ActivityLevel } from '../setupChoices';
export type { ActivityLevel } from '../setupChoices';

export function ActivityLevelStep({
  value,
  onSelect,
}: {
  value: ActivityLevel | null;
  onSelect: (level: ActivityLevel) => void;
}) {
  const { components } = useTheme();
  return (
    <View
      accessibilityRole="radiogroup"
      accessibilityLabel="Activity level"
      style={{ gap: components.choice.gap }}
    >
      {activityChoices.map(({ label, icon, steps, spoken, description }) => (
        <ChoiceCard
          key={label}
          title={label}
          icon={icon}
          badge={steps}
          subtitle={description}
          accessibilityLabel={`${label}, ${spoken} per day. ${description}`}
          selected={value === label}
          onPress={() => onSelect(label)}
        />
      ))}
    </View>
  );
}
