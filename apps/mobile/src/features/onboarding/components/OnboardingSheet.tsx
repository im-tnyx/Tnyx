import { useRef, useState, type ComponentRef, type ReactNode } from 'react';
import Reanimated, {
  cubicBezier,
  useReducedMotion,
} from 'react-native-reanimated';
import { Animated, ScrollView, View } from 'react-native';
import { foundation, useTheme } from '../../../core/theme';
import { AppText, IconButton, BottomSheet } from '../../../core/ui';

const progressCurve = cubicBezier(0.35, 0.91, 0.33, 0.97);

function SetupProgress({ progress }: { progress: number }) {
  const { colors } = useTheme();
  const reducedMotion = useReducedMotion();
  const [trackReady, setTrackReady] = useState(false);
  return (
    <View
      accessible
      accessibilityRole="progressbar"
      accessibilityLabel="Onboarding progress"
      accessibilityValue={{ min: 0, max: 100, now: Math.round(progress) }}
      onLayout={() => setTrackReady(true)}
      style={{
        width: '100%',
        height: foundation.stroke.progress,
        borderRadius: foundation.radius.pill,
        overflow: 'hidden',
        backgroundColor: colors.progressTrack,
      }}
    >
      <Reanimated.View
        style={{
          transitionProperty: 'width',
          transitionDuration: reducedMotion ? 0 : foundation.motion.progress,
          transitionTimingFunction: progressCurve,
          width: `${trackReady || reducedMotion ? progress : 0}%`,
          height: '100%',
          borderRadius: foundation.radius.pill,
          backgroundColor: colors.actionPrimary,
        }}
      />
    </View>
  );
}

export function OnboardingSheet({
  title,
  description,
  progress,
  profile,
  compact,
  immersive,
  contentOpacity,
  notice,
  secondaryAction,
  picker,
  pickerListKey,
  onBack,
  headerAction,
  children,
  footer,
}: {
  title: string;
  description: string;
  progress: number | null;
  profile: ReactNode;
  compact: boolean;
  immersive: boolean;
  contentOpacity: Animated.Value;
  notice: string;
  secondaryAction?: ReactNode;
  picker?: ReactNode;
  pickerListKey?: string;
  onBack: () => void;
  headerAction?: ReactNode;
  children: ReactNode;
  footer: ReactNode;
}) {
  const { colors, components } = useTheme();
  const { sheet } = components;
  const { space, controlMin } = foundation;
  const reducedMotion = useReducedMotion();
  const duration = reducedMotion ? 0 : foundation.motion.stepEnter;
  const form = useRef<ComponentRef<typeof ScrollView>>(null);
  // The active field follows the heading. Keep it visible as the keyboard
  // reduces the form viewport or validation adds a line below the input.
  function revealField() {
    form.current?.scrollToEnd({ animated: false });
  }

  const hasPicker = picker != null;
  const heading = (
    <View
      style={{
        gap: compact ? space.small / 2 : space.small,
        paddingTop: progress !== null && !compact ? space.small : 0,
      }}
    >
      <AppText
        accessibilityRole="header"
        variant={compact ? 'header' : 'sheetTitle'}
      >
        {title}
      </AppText>
      {!!description && (
        <AppText style={{ color: colors.textSecondary }}>{description}</AppText>
      )}
    </View>
  );
  const pickerContent = (
    <Animated.View
      style={{
        gap: compact ? space.small : space.medium,
        opacity: contentOpacity,
      }}
    >
      {heading}
      {picker}
    </Animated.View>
  );

  return (
    <BottomSheet
      compact={compact}
      immersive={immersive}
      aboveSheet={profile}
      header={
        <View
          style={{
            minHeight: sheet.headerMinHeight,
            paddingStart: sheet.headerInset,
            paddingEnd: sheet.headerInset,
            flexDirection: 'row',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <IconButton
            name="arrow_back"
            accessibilityLabel="Back"
            onPress={onBack}
          />
          <View
            pointerEvents="none"
            style={{
              position: 'absolute',
              left: 0,
              right: 0,
              alignItems: 'center',
            }}
          >
            <AppText
              variant="brand"
              maxFontSizeMultiplier={1.1}
              adjustsFontSizeToFit
              numberOfLines={1}
              style={{ width: 88, textAlign: 'center', letterSpacing: 0.8 }}
            >
              TNYX
            </AppText>
          </View>
          {headerAction && (
            <View
              style={{
                width: '50%',
                paddingStart: controlMin,
                paddingEnd: space.small,
                alignItems: 'flex-end',
              }}
            >
              {headerAction}
            </View>
          )}
        </View>
      }
    >
      {progress !== null && <SetupProgress progress={progress} />}
      {immersive ? null : pickerListKey ? (
        <ScrollView
          key={pickerListKey}
          style={{ flexGrow: 0, flexShrink: 1 }}
          bounces={false}
          contentInsetAdjustmentBehavior="never"
        >
          {pickerContent}
        </ScrollView>
      ) : hasPicker ? (
        pickerContent
      ) : (
        <ScrollView
          ref={form}
          style={{ flexGrow: 0, flexShrink: 1 }}
          bounces={false}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="on-drag"
          contentInsetAdjustmentBehavior="never"
          onLayout={revealField}
          onContentSizeChange={revealField}
        >
          <Animated.View
            style={{
              gap: compact ? space.small / 2 : space.small,
              opacity: contentOpacity,
            }}
          >
            {heading}
            {children}
          </Animated.View>
        </ScrollView>
      )}
      <Reanimated.View
        style={{
          transitionProperty: 'minHeight',
          transitionDuration: duration,
          minHeight: secondaryAction
            ? controlMin
            : foundation.type.caption.lineHeight,
          flexDirection: 'row',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'center',
          gap: space.small,
        }}
      >
        <AppText
          variant="caption"
          accessibilityLiveRegion="polite"
          style={{
            color: colors.textSubtle,
            flexShrink: 1,
            flexGrow: secondaryAction ? 1 : 0,
            textAlign: secondaryAction ? 'left' : 'center',
          }}
        >
          {notice}
        </AppText>
        {secondaryAction}
      </Reanimated.View>
      {footer}
    </BottomSheet>
  );
}
