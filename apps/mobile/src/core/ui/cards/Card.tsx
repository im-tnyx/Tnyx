import { View, type ViewProps } from 'react-native';
import { GlassView } from 'expo-glass-effect';
import { foundation, useTheme } from '../../theme';

export function Card({ children, style, ...props }: ViewProps) {
  const t = useTheme();
  const cardStyle = [
    {
      padding: foundation.space.large,
      gap: foundation.space.medium,
      borderRadius: t.components.card.radius,
      borderWidth: 1,
      borderColor: t.components.card.border,
    },
    style,
  ];
  return t.material === 'glass' ? (
    <GlassView {...props} colorScheme={t.mode} style={cardStyle}>
      {children}
    </GlassView>
  ) : (
    <View
      {...props}
      style={[cardStyle, { backgroundColor: t.components.card.background }]}
    >
      {children}
    </View>
  );
}
