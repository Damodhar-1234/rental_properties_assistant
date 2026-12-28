import { useEffect, useRef, useState } from 'react';
import { Animated, Easing, StyleSheet, View } from 'react-native';
import Svg, { Circle, Defs, LinearGradient, Rect, Stop } from 'react-native-svg';

import { native, useLoop, useReducedMotion } from './motion';
import { colors } from './theme';

// The skyline is drawn on a 390 x 200 grid and scaled to the width of the screen.
const WIDTH = 390;
const HEIGHT = 200;
const TRACK = 176;
const VIEW_BOX = `0 0 ${WIDTH} ${HEIGHT}`;
export const WINDOW_GROUPS = 6;

const FAR = [
  [0, 84, 38], [44, 60, 30], [80, 96, 44], [130, 44, 34], [170, 78, 46],
  [222, 54, 32], [260, 88, 40], [306, 48, 36], [348, 76, 42],
];
const NEAR = [
  [-6, 112, 52], [52, 86, 44], [102, 124, 58], [166, 72, 48],
  [220, 108, 54], [280, 80, 46], [332, 118, 64],
];

/** Windows are split into groups so that lighting many costs only a few animations. */
const windows = NEAR.flatMap(([x, y, width], building) => {
  const cells: { x: number; y: number; group: number }[] = [];
  const columns = Math.floor((width - 10) / 11);
  const inset = (width - columns * 11 + 5) / 2;
  for (let row = 0; y + 10 + row * 14 < TRACK - 10; row++) {
    for (let column = 0; column < columns; column++) {
      const hash = (building * 7 + row * 5 + column * 11 + row * column * 3) % 9;
      if (hash < WINDOW_GROUPS) {
        cells.push({ x: x + inset + column * 11, y: y + 10 + row * 14, group: hash });
      }
    }
  }
  return cells;
});

function WindowGroup({ group, lit, twinkle }: { group: number; lit: boolean; twinkle: boolean }) {
  const glow = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const to = (toValue: number, duration: number) =>
      Animated.timing(glow, { toValue, duration, useNativeDriver: native });
    const animation = twinkle
      ? Animated.loop(
          Animated.sequence([to(1, 500 + group * 130), to(1, 700), to(0.12, 600 + group * 90)]),
        )
      : to(lit ? 1 : 0, 450);
    animation.start();
    return () => animation.stop();
  }, [glow, group, lit, twinkle]);
  return (
    <Animated.View style={[StyleSheet.absoluteFill, { opacity: glow }]}>
      <Svg width="100%" height="100%" viewBox={VIEW_BOX}>
        {windows
          .filter((cell) => cell.group === group)
          .map((cell) => (
            <Rect
              key={`${cell.x}-${cell.y}`}
              x={cell.x}
              y={cell.y}
              width={6}
              height={8}
              rx={1}
              fill={colors.window}
            />
          ))}
      </Svg>
    </Animated.View>
  );
}

type Props = {
  /** How many groups of windows are lit, 0 to WINDOW_GROUPS. */
  lit: number;
  searching?: boolean;
};

/** Dusk sky and skyline. Fills its parent; the city stands on the bottom edge. */
export function City({ lit, searching = false }: Props) {
  const [width, setWidth] = useState(0);
  const moving = !useReducedMotion();
  const scale = width / WIDTH;
  const train = useLoop(searching ? 4200 : 9000, moving);
  const moon = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    const rise = Animated.timing(moon, {
      toValue: lit / WINDOW_GROUPS,
      duration: 900,
      easing: Easing.out(Easing.cubic),
      useNativeDriver: native,
    });
    rise.start();
    return () => rise.stop();
  }, [lit, moon]);

  return (
    <View
      style={[StyleSheet.absoluteFill, styles.clip]}
      onLayout={(event) => setWidth(event.nativeEvent.layout.width)}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      aria-hidden
      pointerEvents="none"
    >
      <Svg width="100%" height="100%" preserveAspectRatio="none" viewBox="0 0 1 1">
        <Defs>
          <LinearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
            <Stop offset="0" stopColor={colors.skyTop} />
            <Stop offset="0.55" stopColor={colors.skyMid} />
            <Stop offset="1" stopColor={colors.skyLow} />
          </LinearGradient>
        </Defs>
        <Rect width="1" height="1" fill="url(#sky)" />
      </Svg>

      {width > 0 && (
        <View style={[styles.skyline, { height: HEIGHT * scale }]}>
          <Animated.View
            style={{
              position: 'absolute',
              right: 44 * scale,
              top: 10 * scale,
              transform: [
                {
                  translateY: moon.interpolate({
                    inputRange: [0, 1],
                    outputRange: [70 * scale, -4 * scale],
                  }),
                },
              ],
            }}
          >
            <Svg width={44 * scale} height={44 * scale} viewBox="0 0 44 44">
              <Circle cx={22} cy={22} r={22} fill={colors.window} opacity={0.18} />
              <Circle cx={22} cy={22} r={14} fill="#FFF3CF" />
            </Svg>
          </Animated.View>

          <Svg style={StyleSheet.absoluteFill} width="100%" height="100%" viewBox={VIEW_BOX}>
            {FAR.map(([x, y, w]) => (
              <Rect key={x} x={x} y={y} width={w} height={HEIGHT - y} fill={colors.far} />
            ))}
            {NEAR.map(([x, y, w]) => (
              <Rect key={x} x={x} y={y} width={w} height={HEIGHT - y} rx={2} fill={colors.near} />
            ))}
          </Svg>

          {Array.from({ length: WINDOW_GROUPS }, (_, group) => (
            <WindowGroup
              key={group}
              group={group}
              lit={group < lit}
              twinkle={searching && moving}
            />
          ))}

          <Svg style={StyleSheet.absoluteFill} width="100%" height="100%" viewBox={VIEW_BOX}>
            <Rect y={TRACK} width={WIDTH} height={5} fill="#3C7683" />
            {[20, 95, 170, 245, 320].map((x) => (
              <Rect key={x} x={x} y={TRACK + 5} width={9} height={30} fill="#2F6370" />
            ))}
          </Svg>
          {moving && (
            <Animated.View
              style={{
                position: 'absolute',
                top: (TRACK - 13) * scale,
                transform: [
                  {
                    translateX: train.interpolate({
                      inputRange: [0, 1],
                      outputRange: [-130 * scale, width + 20],
                    }),
                  },
                ],
              }}
            >
              <Svg width={120 * scale} height={13 * scale} viewBox="0 0 120 13">
                {[0, 40, 80].map((x) => (
                  <Rect key={x} x={x} width={38} height={13} rx={3} fill="#F4F8F8" />
                ))}
                {[4, 15, 26, 44, 55, 66, 84, 95, 106].map((x) => (
                  <Rect key={x} x={x} y={3} width={8} height={5} rx={1} fill={colors.skyMid} />
                ))}
                <Rect y={10} width={118} height={2} fill={colors.accent} />
              </Svg>
            </Animated.View>
          )}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  clip: { overflow: 'hidden' },
  skyline: { position: 'absolute', left: 0, right: 0, bottom: 0 },
});
