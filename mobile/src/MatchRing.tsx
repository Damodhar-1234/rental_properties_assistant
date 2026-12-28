import { useEffect, useRef } from 'react';
import { Animated, Easing, StyleSheet, Text, View } from 'react-native';
import Svg, { Circle } from 'react-native-svg';

import { useReducedMotion } from './motion';
import { colors } from './theme';

const AnimatedCircle = Animated.createAnimatedComponent(Circle);
const RADIUS = 25;
const LENGTH = 2 * Math.PI * RADIUS;

/** The match score, drawn as a ring that sweeps up to its value. */
export function MatchRing({ score, delay }: { score: number; delay: number }) {
  const value = Math.min(Math.max(score, 0), 100);
  const reduced = useReducedMotion();
  const offset = useRef(new Animated.Value(LENGTH)).current;
  useEffect(() => {
    const sweep = Animated.timing(offset, {
      toValue: LENGTH * (1 - value / 100),
      duration: reduced ? 0 : 1100,
      delay: reduced ? 0 : delay + 200,
      easing: Easing.out(Easing.cubic),
      useNativeDriver: false, // SVG properties cannot use it
    });
    sweep.start();
    return () => sweep.stop();
  }, [delay, offset, reduced, value]);
  return (
    <View style={styles.box} accessible accessibilityLabel={`${value}% match`}>
      <Svg width={60} height={60} viewBox="0 0 60 60" style={styles.ring}>
        <Circle cx={30} cy={30} r={RADIUS} stroke={colors.border} strokeWidth={6} fill="none" />
        <AnimatedCircle
          cx={30}
          cy={30}
          r={RADIUS}
          stroke={colors.accent}
          strokeWidth={6}
          strokeLinecap="round"
          strokeDasharray={LENGTH}
          strokeDashoffset={offset}
          fill="none"
        />
      </Svg>
      <Text style={styles.text}>{value}%</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { width: 60, height: 60, alignItems: 'center', justifyContent: 'center' },
  ring: { position: 'absolute', transform: [{ rotate: '-90deg' }] },
  text: { fontSize: 15, fontWeight: '700', color: colors.text },
});
