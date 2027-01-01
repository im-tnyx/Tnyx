import { useEffect, useState } from 'react';
import {
  Animated,
  Easing,
  View,
  useAnimatedValue,
  useWindowDimensions,
} from 'react-native';
import { useReducedMotion } from 'react-native-reanimated';
import { foundation, useTheme } from '../../../core/theme';
import { AppText, Icon } from '../../../core/ui';

const { space, motion } = foundation;

// Paired side bursts stay clear of the header and the sheet. Each piece
// follows the same native animation, with a short arc and a gentle fall.
function Confetti({ size, burst }: { size: number; burst: Animated.Value }) {
  const { colors } = useTheme();
  const { width } = useWindowDimensions();
  const reach = Math.min(size * 0.74, width / 2 - space.inset);
  return (
    <Animated.View
      pointerEvents="none"
      style={{
        position: 'absolute',
        inset: 0,
        opacity: burst.interpolate({
          inputRange: [0, 0.12, 0.5, 1],
          outputRange: [0, 1, 1, 0],
        }),
      }}
    >
      {Array.from({ length: 16 }, (_, i) => {
        const side = i % 2 === 0 ? 1 : -1;
        const angle = ((i - 7.5) * Math.PI) / 26;
        const travel = Math.cos(angle) * side;
        const lift = Math.sin(angle) * size;
        const dot = i % 3 === 0;
        return (
          <Animated.View
            key={i}
            style={{
              position: 'absolute',
              top: '50%',
              left: '50%',
              width: dot ? 5 : 4,
              height: dot ? 5 : 10,
              borderRadius: dot ? 3 : 1,
              backgroundColor: i % 3 === 1 ? colors.textMuted : colors.accent,
              transform: [
                {
                  translateX: burst.interpolate({
                    inputRange: [0, 0.5, 1],
                    outputRange: [size * 0.47, reach * 0.92, reach].map(
                      (r) => travel * r,
                    ),
                  }),
                },
                {
                  translateY: burst.interpolate({
                    inputRange: [0, 0.45, 1],
                    outputRange: [
                      lift * 0.4,
                      lift * 0.54 - size * 0.12,
                      lift * 0.51 + size * 0.15,
                    ],
                  }),
                },
                {
                  rotate: burst.interpolate({
                    inputRange: [0, 1],
                    outputRange: [`${i * 43}deg`, `${i * 43 + side * 220}deg`],
                  }),
                },
              ],
            }}
          />
        );
      })}
    </Animated.View>
  );
}

// Each half reveals one continuous stroke. Only the numeric label needs JS
// updates. The two transforms and the burst run on the native driver.
const size = 116;
const radius = size / 2;
const disc = { width: size, height: size };
const outline = { ...disc, borderRadius: radius, borderWidth: 6 };
const half = { width: radius, height: size, overflow: 'hidden' as const };

function Sweep({
  progress,
  second,
}: {
  progress: Animated.Value;
  second: boolean;
}) {
  const { colors } = useTheme();
  return (
    <View
      style={{
        ...half,
        position: 'absolute',
        top: 0,
        left: second ? 0 : radius,
      }}
    >
      <Animated.View
        style={{
          ...disc,
          left: second ? 0 : -radius,
          transform: [
            {
              rotate: progress.interpolate({
                inputRange: second ? [0.5, 1] : [0, 0.5],
                outputRange: ['0deg', '180deg'],
                extrapolate: 'clamp',
              }),
            },
          ],
        }}
      >
        <View
          style={{ ...half, alignSelf: second ? 'flex-end' : 'flex-start' }}
        >
          <View
            style={{
              ...outline,
              left: second ? -radius : 0,
              borderColor: colors.actionPrimary,
            }}
          />
        </View>
      </Animated.View>
    </View>
  );
}

export function SetupRing({
  checked,
  total,
  title,
}: {
  checked: number;
  total: number;
  title: string;
}) {
  const { colors } = useTheme();
  const reduced = useReducedMotion();
  const reveal = useAnimatedValue(0);
  const burst = useAnimatedValue(0);
  const [shown, setShown] = useState(0);
  const fraction = total > 0 ? checked / total : 0;

  // This visualizes local validation only. It never gates navigation or
  // reports a network operation. Reduced motion goes straight to the result.
  useEffect(() => {
    if (reduced) {
      reveal.setValue(fraction);
      return;
    }
    const listener = reveal.addListener(({ value }) => setShown(value));
    Animated.timing(reveal, {
      toValue: fraction,
      duration: motion.progress,
      easing: Easing.out(Easing.quad),
      useNativeDriver: true,
    }).start(({ finished }) => {
      if (finished) setShown(fraction);
    });
    return () => {
      reveal.removeListener(listener);
      reveal.stopAnimation();
    };
  }, [fraction, reduced, reveal]);

  const visible = reduced ? fraction : Math.min(fraction, shown);
  const complete = visible === 1;
  const unit = total === 1 ? 'step' : 'steps';
  useEffect(() => {
    if (!complete || reduced) return;
    Animated.timing(burst, {
      toValue: 1,
      duration: motion.stepEnter * 4,
      useNativeDriver: true,
    }).start();
    return () => burst.stopAnimation();
  }, [complete, reduced, burst]);

  return (
    <View style={{ alignItems: 'center', gap: space.large }}>
      <View
        accessible
        accessibilityRole="progressbar"
        accessibilityLabel="Setup checks"
        accessibilityValue={{
          min: 0,
          max: total,
          now: checked,
          text: `${checked} of ${total} ${unit} checked`,
        }}
        style={{
          ...disc,
          direction: 'ltr',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <View
          style={{
            ...outline,
            position: 'absolute',
            borderColor: complete ? colors.actionPrimary : colors.progressTrack,
          }}
        />
        {!complete && (
          <>
            <Sweep progress={reveal} second={false} />
            <Sweep progress={reveal} second />
          </>
        )}
        {complete && !reduced && <Confetti size={size} burst={burst} />}
        {complete ? (
          <Animated.View
            style={{
              transform: [
                {
                  scale: reduced
                    ? 1.9
                    : burst.interpolate({
                        inputRange: [0, 0.25, 0.43, 1],
                        outputRange: [0, 2.1, 1.9, 1.9],
                      }),
                },
              ],
            }}
          >
            <Icon name="check" />
          </Animated.View>
        ) : (
          <AppText
            variant="sheetTitle"
            maxFontSizeMultiplier={1.25}
            numberOfLines={1}
            adjustsFontSizeToFit
            style={{ fontVariant: ['tabular-nums'], maxWidth: '80%' }}
          >{`${Math.round(visible * 100)}%`}</AppText>
        )}
      </View>
      {/* Reserve the title's space so the ring stays still as the check appears. */}
      <Animated.View
        accessibilityElementsHidden={!complete}
        importantForAccessibility={complete ? 'auto' : 'no-hide-descendants'}
        style={{
          opacity: !complete
            ? 0
            : reduced
              ? 1
              : burst.interpolate({
                  inputRange: [0, 0.3, 1],
                  outputRange: [0, 1, 1],
                }),
        }}
      >
        <AppText
          variant="sheetTitle"
          accessibilityRole="header"
          style={{ textAlign: 'center' }}
        >
          {title}
        </AppText>
      </Animated.View>
    </View>
  );
}
