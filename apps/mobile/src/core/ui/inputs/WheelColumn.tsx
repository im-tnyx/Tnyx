import {
  memo,
  useEffect,
  useEffectEvent,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import {
  Animated,
  Pressable,
  View,
  useAnimatedValue,
  type FlatList,
} from 'react-native';
import { useReducedMotion } from 'react-native-reanimated';
import { useTheme } from '../../theme';
import { AppText } from '../typography/AppText';

export type WheelColumnProps = {
  label: string;
  items: readonly string[];
  index: number;
  onSelect: (index: number) => void;
};

export function WheelColumn({
  label,
  items,
  index,
  onSelect,
}: WheelColumnProps) {
  const {
    components: { wheel },
  } = useTheme();
  const { height, rowHeight } = wheel;
  const reducedMotion = useReducedMotion();
  const scroll = useRef<FlatList<string>>(null);
  const [initial] = useState(() => ({ x: 0, y: index * rowHeight }));
  const offset = useAnimatedValue(initial.y);
  const position = useRef(index);
  const dragging = useRef(false);
  const count = items.length;
  const offsets = useMemo(
    () => Array.from({ length: count }, (_, i) => i * rowHeight),
    [count, rowHeight],
  );

  // A different wheel can shorten this one, e.g. January 31 → February.
  useLayoutEffect(() => {
    if (position.current === index) return;
    if (dragging.current && position.current < items.length) return;
    dragging.current = false;
    position.current = index;
    scroll.current?.scrollToOffset({
      offset: index * rowHeight,
      animated: false,
    });
  }, [index, items.length, rowHeight]);

  function choose(next: number) {
    if (next < 0 || next >= items.length) return;
    dragging.current = false;
    position.current = next;
    scroll.current?.scrollToOffset({
      offset: next * rowHeight,
      animated: !reducedMotion,
    });
    onSelect(next);
  }

  function track(y: number) {
    if (!dragging.current) return;
    const next = Math.max(
      0,
      Math.min(items.length - 1, Math.round(y / rowHeight)),
    );
    if (next === position.current) return;
    position.current = next;
    onSelect(next);
  }

  // Keep the native event attached as the selected index changes.
  const onScroll = useMemo(
    () =>
      Animated.event([{ nativeEvent: { contentOffset: { y: offset } } }], {
        useNativeDriver: true,
      }),
    [offset],
  );
  const onMove = useEffectEvent(track);
  useEffect(() => {
    const id = offset.addListener(({ value }) => onMove(value));
    return () => offset.removeListener(id);
  }, [offset]);

  return (
    <View
      style={{ flex: 1, height }}
      accessible
      accessibilityRole="adjustable"
      accessibilityLabel={label}
      accessibilityValue={{ text: items[index] }}
      accessibilityActions={[
        { name: 'increment' },
        { name: 'decrement' },
        { name: 'activate' },
      ]}
      onAccessibilityAction={({ nativeEvent: { actionName } }) => {
        if (actionName === 'increment') choose(index + 1);
        if (actionName === 'decrement') choose(index - 1);
        if (actionName === 'activate') choose(index);
      }}
    >
      <Animated.FlatList<string>
        ref={scroll}
        data={items}
        // The native offset centers the selection. Start the render window
        // just above it so both neighbours paint on the first frame.
        initialScrollIndex={Math.max(
          0,
          Math.min(count - 1, initial.y / rowHeight - 2),
        )}
        initialNumToRender={9}
        windowSize={7}
        maxToRenderPerBatch={12}
        updateCellsBatchingPeriod={16}
        getItemLayout={(_, i) => ({
          length: rowHeight,
          offset: i * rowHeight,
          index: i,
        })}
        accessibilityElementsHidden
        importantForAccessibility="no-hide-descendants"
        showsVerticalScrollIndicator={false}
        bounces={false}
        overScrollMode="never"
        contentInsetAdjustmentBehavior="never"
        contentOffset={initial}
        contentContainerStyle={{ paddingVertical: (height - rowHeight) / 2 }}
        decelerationRate="fast"
        snapToOffsets={offsets}
        scrollEventThrottle={16}
        onScroll={onScroll}
        onScrollBeginDrag={() => {
          dragging.current = true;
        }}
        onScrollEndDrag={({ nativeEvent }) => {
          track(nativeEvent.contentOffset.y);
        }}
        onMomentumScrollEnd={({ nativeEvent }) => {
          track(nativeEvent.contentOffset.y);
          dragging.current = false;
        }}
        renderItem={({ item, index: i }) => (
          <Pressable
            accessible={false}
            style={{ height: rowHeight, justifyContent: 'center' }}
            onPress={() => choose(i)}
          >
            <WheelLabel
              item={item}
              index={i}
              reducedMotion={reducedMotion}
              offset={offset}
            />
          </Pressable>
        )}
      />
    </View>
  );
}

// Keep the native animation graph intact as the selected value changes.
const WheelLabel = memo(function WheelLabel({
  item,
  index,
  reducedMotion,
  offset,
}: {
  item: string;
  index: number;
  reducedMotion: boolean;
  offset: Animated.Value;
}) {
  const {
    components: { wheel },
  } = useTheme();
  const { rowHeight } = wheel;
  const middle = index * rowHeight;
  const range = {
    inputRange: [
      middle - 2 * rowHeight,
      middle - rowHeight,
      middle,
      middle + rowHeight,
      middle + 2 * rowHeight,
    ],
    extrapolate: 'clamp' as const,
  };
  return (
    <Animated.View
      style={{
        opacity: offset.interpolate({
          ...range,
          outputRange: [0.22, 0.48, 1, 0.48, 0.22],
        }),
        transform: reducedMotion
          ? undefined
          : [
              { perspective: wheel.perspective },
              {
                rotateX: offset.interpolate({
                  ...range,
                  outputRange: ['-48deg', '-20deg', '0deg', '20deg', '48deg'],
                }),
              },
              {
                scale: offset.interpolate({
                  ...range,
                  outputRange: [0.72, 0.8, 1, 0.8, 0.72],
                }),
              },
            ],
      }}
    >
      <AppText
        variant="header"
        numberOfLines={1}
        adjustsFontSizeToFit
        maxFontSizeMultiplier={wheel.maxFontScale}
        style={{
          textAlign: 'center',
          fontSize: wheel.fontSize,
          fontVariant: ['tabular-nums'],
        }}
      >
        {item}
      </AppText>
    </Animated.View>
  );
});
