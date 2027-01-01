import { useState } from 'react';
import { ScrollView, View, useWindowDimensions } from 'react-native';
import Animated, {
  FadeInDown,
  LinearTransition,
  useReducedMotion,
} from 'react-native-reanimated';
import { foundation, useTheme } from '../../../core/theme';
import { AppText, Icon, type IconName } from '../../../core/ui';
import { sexChoices, type SexChoice } from '../setupChoices';

const { space, radius, motion, controlMin } = foundation;

type Detail = { icon: IconName; value: string };

type Props = {
  inline: boolean;
  aboveList: boolean;
  username: string;
  name: string;
  age: number | null;
  sex: SexChoice | null;
  details: readonly Detail[];
};

function initials(name: string, username: string) {
  const words = (name || username).split(/\s+/);
  const ends = words.length > 1 ? [words[0]!, words[words.length - 1]!] : words;
  return ends
    .map((word) => Array.from(word)[0])
    .join('')
    .toUpperCase();
}

function ProfileInitials({ letters, size }: { letters: string; size: number }) {
  const { colors } = useTheme();
  const small = size <= controlMin;
  return (
    <View
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      style={{
        width: size,
        height: size,
        padding: small ? 0 : space.small / 2,
        borderWidth: small ? 0 : 1,
        borderColor: colors.progressTrack,
        borderRadius: radius.pill,
      }}
    >
      <View
        style={{
          flex: 1,
          alignItems: 'center',
          justifyContent: 'center',
          backgroundColor: colors.actionPrimary,
          borderRadius: radius.pill,
        }}
      >
        {letters ? (
          <AppText
            variant={
              small ? 'label' : size < controlMin * 2 ? 'header' : 'title'
            }
            adjustsFontSizeToFit
            numberOfLines={1}
            style={{ color: colors.actionForeground, maxWidth: '85%' }}
          >
            {letters}
          </AppText>
        ) : (
          <Icon name="alternate_email" tone="actionForeground" />
        )}
      </View>
    </View>
  );
}

function ProfileBadge({
  icon,
  value,
  compact,
  hideIcon = false,
  spoken,
}: Detail & {
  compact: boolean;
  hideIcon?: boolean;
  spoken?: string;
}) {
  const { colors } = useTheme();
  const reduced = useReducedMotion();
  const { fontScale } = useWindowDimensions();
  const minHeight = Math.max(
    40,
    Math.ceil(foundation.type.label.lineHeight * fontScale) + space.small,
  );
  return (
    <Animated.View
      accessible
      accessibilityLabel={spoken ?? value}
      entering={reduced ? undefined : FadeInDown.duration(motion.stepEnter)}
      layout={reduced ? undefined : LinearTransition.duration(motion.stepEnter)}
      style={{
        flexDirection: 'row',
        alignItems: 'center',
        justifyContent: 'center',
        maxWidth: '100%',
        paddingHorizontal: hideIcon
          ? space.small / 2
          : compact
            ? space.small
            : space.inset,
        minHeight,
        gap: compact ? space.small / 2 : space.small,
        backgroundColor: colors.surface,
        borderRadius: radius.pill,
        borderColor: colors.progressTrack,
        borderWidth: 1,
      }}
    >
      {!hideIcon && <Icon name={icon} size="small" tone="textSecondary" />}
      <AppText
        variant="label"
        style={{ flexShrink: 1, fontVariant: ['tabular-nums'] }}
      >
        {value}
      </AppText>
    </Animated.View>
  );
}

export function ProfilePreview({
  username,
  name,
  age,
  sex,
  details,
  inline,
  aboveList,
}: Props) {
  const { colors } = useTheme();
  const { width, height, fontScale } = useWindowDimensions();
  // Measure the space left by the sheet and the keyboard, including on rotation.
  const [available, setAvailable] = useState(height);
  const [compactHeight, setCompactHeight] = useState(0);
  // Reserve room to wrap measurements without changing the badge size.
  const summary = details.length > 2;
  const extraRow = summary && width < 400 * fontScale ? controlMin : 0;
  const compact = inline || available < (200 + extraRow) * fontScale;
  const roomy = !compact && available >= (272 + extraRow) * fontScale;
  const choice = sexChoices.find((option) => option.label === sex);
  // On short screens preserve room for the unit summary beside age and sex.
  const compactUnits = compact && aboveList && details.length === 1;
  const textOnly = compact && (details.length > 1 || compactUnits);
  const narrowMeasurements = textOnly && width < 320 * fontScale;
  // Don't leave half an avatar peeking out when a short keyboard viewport
  // cannot fit even the compact identity row. Measure the wrapper throughout.
  const hideIdentity =
    inline &&
    available <
      Math.max(
        controlMin,
        (foundation.type.label.lineHeight +
          foundation.type.caption.lineHeight) *
          fontScale,
      );
  const flank =
    !compact && width >= 360 * fontScale && age !== null && !!choice;
  const ageBadge = age !== null && (
    <ProfileBadge
      compact={compact}
      hideIcon={textOnly}
      icon="calendar_today"
      value={`${age} ${age === 1 ? 'yr' : 'yrs'}`}
      spoken={`${age} ${age === 1 ? 'year' : 'years'} old`}
    />
  );
  const sexBadge = choice && (
    <ProfileBadge
      compact={compact}
      hideIcon={textOnly}
      icon={choice.icon}
      value={choice.label}
    />
  );
  const avatar = (
    <ProfileInitials
      letters={initials(name, username)}
      size={
        inline
          ? controlMin - space.small
          : compact
            ? controlMin
            : roomy
              ? controlMin * 2 + space.medium
              : controlMin + space.large
      }
    />
  );
  const identity =
    name || username ? (
      <View
        style={{
          flexShrink: 1,
          alignItems: compact ? 'flex-start' : 'center',
          maxWidth: '100%',
        }}
      >
        {!!name && (
          <AppText
            variant={compact ? 'label' : 'header'}
            numberOfLines={1}
            adjustsFontSizeToFit
          >
            {name}
          </AppText>
        )}
        {!!username && (
          <AppText
            variant={compact ? 'caption' : name ? 'body' : 'header'}
            numberOfLines={1}
            adjustsFontSizeToFit
            style={{ color: name ? colors.textMuted : colors.textPrimary }}
          >{`@${username}`}</AppText>
        )}
      </View>
    ) : null;
  const badges = details.map((detail) => (
    <ProfileBadge
      key={detail.icon}
      {...detail}
      hideIcon={compactUnits || narrowMeasurements}
      compact={compact}
    />
  ));
  return (
    <ScrollView
      style={{
        flex: 1,
        // Reserve the wrapped profile's height only when the list can shrink.
        minHeight: aboveList
          ? Math.min(
              height / 3,
              Math.max(controlMin * 2, compactHeight + space.small),
            )
          : 0,
      }}
      onLayout={({ nativeEvent }) => setAvailable(nativeEvent.layout.height)}
      contentContainerStyle={{
        flexGrow: 1,
        justifyContent: 'center',
        alignItems: 'center',
        paddingHorizontal: compact ? space.small : space.medium,
        paddingVertical: inline ? 0 : compact ? space.small / 2 : space.small,
      }}
      bounces={false}
      keyboardShouldPersistTaps="handled"
      contentInsetAdjustmentBehavior="never"
    >
      {!hideIdentity && (
        <View
          onLayout={
            aboveList && compact
              ? ({ nativeEvent }) => setCompactHeight(nativeEvent.layout.height)
              : undefined
          }
          style={{
            width: '100%',
            maxWidth: foundation.contentMax,
            alignItems: 'center',
            gap: compact ? space.small / 2 : roomy ? space.medium : space.small,
          }}
        >
          <View
            style={{
              flexDirection: 'row',
              alignItems: 'center',
              justifyContent: 'center',
              gap: compact ? space.inset : space.small,
            }}
          >
            {flank && (
              <View style={{ flex: 1, alignItems: 'flex-end' }}>
                {ageBadge}
              </View>
            )}
            {avatar}
            {flank && (
              <View style={{ flex: 1, alignItems: 'flex-start' }}>
                {sexBadge}
              </View>
            )}
            {compact && identity}
          </View>
          {!compact && identity}
          {!inline &&
            (details.length > 0 || (!flank && (ageBadge || sexBadge))) && (
              <View
                style={{
                  flexDirection: 'row',
                  alignItems: 'center',
                  justifyContent: 'center',
                  flexWrap: 'wrap',
                  gap: compact ? space.small / 2 : space.small,
                }}
              >
                {!flank && ageBadge}
                {!flank && sexBadge}
                {badges}
              </View>
            )}
        </View>
      )}
    </ScrollView>
  );
}
