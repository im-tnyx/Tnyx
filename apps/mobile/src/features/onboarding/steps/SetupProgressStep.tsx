import { ScrollView } from 'react-native';
import { foundation } from '../../../core/theme';
import { SetupRing } from '../components/SetupRing';

export function SetupProgressStep({
  checked,
  total,
  title,
}: {
  checked: number;
  total: number;
  title: string;
}) {
  return (
    <ScrollView
      style={{ flex: 1 }}
      contentContainerStyle={{
        flexGrow: 1,
        alignItems: 'center',
        justifyContent: 'center',
        paddingHorizontal: foundation.space.medium,
        paddingVertical: foundation.space.large,
      }}
      bounces={false}
      contentInsetAdjustmentBehavior="never"
    >
      <SetupRing checked={checked} total={total} title={title} />
    </ScrollView>
  );
}
