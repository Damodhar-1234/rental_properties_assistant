import { useRef, useState } from 'react';
import { PanResponder, StyleSheet, View } from 'react-native';

import { tick } from './motion';
import { colors } from './theme';

const LIMIT = 100_000;
const STEP = 1_000;
const THUMB = 30;

type Props = { min: number; max: number; onChange: (min: number, max: number) => void };

/** Two-thumb slider. The text fields above it do the same job for screen readers. */
export function RentSlider({ min, max, onChange }: Props) {
  const [width, setWidth] = useState(0);
  const low = Math.min(min, LIMIT);
  const high = Math.min(Math.max(max, low), LIMIT);

  // The responder is created once, so it reads current values through this ref.
  const live = useRef({ low, high, width, onChange });
  live.current = { low, high, width, onChange };
  const drag = useRef({ thumb: 'high' as 'low' | 'high', start: 0 });

  const responder = useRef(
    PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onMoveShouldSetPanResponder: () => true,
      onPanResponderTerminationRequest: () => false, // do not let the page scroll steal it
      onPanResponderGrant: (event) => {
        const now = live.current;
        const value = ((event.nativeEvent.locationX - THUMB / 2) / now.width) * LIMIT;
        const thumb = Math.abs(value - now.low) < Math.abs(value - now.high) ? 'low' : 'high';
        drag.current = { thumb, start: now[thumb] };
      },
      onPanResponderMove: (_, gesture) => {
        const now = live.current;
        if (!now.width) return;
        const raw = drag.current.start + (gesture.dx / now.width) * LIMIT;
        const value = Math.round(Math.min(Math.max(raw, 0), LIMIT) / STEP) * STEP;
        const next =
          drag.current.thumb === 'low'
            ? { low: Math.min(value, now.high - STEP), high: now.high }
            : { low: now.low, high: Math.max(value, now.low + STEP) };
        if (next.low === now.low && next.high === now.high) return;
        tick();
        now.onChange(Math.max(next.low, 0), next.high);
      },
    }),
  ).current;

  const x = (value: number) => (value / LIMIT) * width;
  return (
    <View style={styles.touch} {...responder.panHandlers} testID="rent-slider" aria-hidden>
      <View
        style={styles.track}
        pointerEvents="none"
        onLayout={(event) => setWidth(event.nativeEvent.layout.width)}
      >
        <View style={[styles.fill, { left: x(low), width: x(high) - x(low) }]} />
        <View style={[styles.thumb, { left: x(low) - THUMB / 2 }]} />
        <View style={[styles.thumb, { left: x(high) - THUMB / 2 }]} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  touch: { height: 48, justifyContent: 'center', paddingHorizontal: THUMB / 2 },
  track: { height: 6, borderRadius: 3, backgroundColor: colors.border },
  fill: { position: 'absolute', height: 6, borderRadius: 3, backgroundColor: colors.accent },
  thumb: {
    position: 'absolute',
    top: 3 - THUMB / 2,
    width: THUMB,
    height: THUMB,
    borderRadius: THUMB / 2,
    borderWidth: 3,
    borderColor: colors.accent,
    backgroundColor: colors.card,
  },
});
