import * as Haptics from 'expo-haptics';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import {
  AccessibilityInfo,
  Animated,
  Easing,
  Platform,
  Pressable,
  type PressableProps,
  type StyleProp,
  type ViewStyle,
} from 'react-native';

/** Animations run on the UI thread on phones; browsers do not support that mode. */
export const native = Platform.OS !== 'web';

/** Respects the phone's Reduce Motion setting. */
export function useReducedMotion() {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    AccessibilityInfo.isReduceMotionEnabled().then(setReduced).catch(() => {});
    const subscription = AccessibilityInfo.addEventListener('reduceMotionChanged', setReduced);
    return () => subscription.remove();
  }, []);
  return reduced;
}

export function tick() {
  if (native) Haptics.selectionAsync().catch(() => {});
}

/** A value that runs 0 to 1 for ever, or rests at 0 when disabled. */
export function useLoop(duration: number, enabled: boolean) {
  const value = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    if (!enabled) return;
    const loop = Animated.loop(
      Animated.timing(value, {
        toValue: 1,
        duration,
        easing: Easing.linear,
        useNativeDriver: native,
      }),
    );
    loop.start();
    return () => {
      loop.stop();
      value.setValue(0);
    };
  }, [duration, enabled, value]);
  return value;
}

type RiseProps = { delay?: number; children: ReactNode; style?: StyleProp<ViewStyle> };

/** Fades and lifts its children into place once, when they first appear. */
export function Rise({ delay = 0, children, style }: RiseProps) {
  const reduced = useReducedMotion();
  const value = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const animation = Animated.spring(value, {
      toValue: 1,
      delay,
      tension: 50,
      friction: 9,
      useNativeDriver: native,
    });
    animation.start();
    return () => animation.stop();
  }, [delay, value]);
  const translateY = value.interpolate({ inputRange: [0, 1], outputRange: [reduced ? 0 : 36, 0] });
  return (
    <Animated.View style={[style, { opacity: value, transform: [{ translateY }] }]}>
      {children}
    </Animated.View>
  );
}

const AnimatedPressable = Animated.createAnimatedComponent(Pressable);

type TapProps = Omit<PressableProps, 'style' | 'children'> & {
  style?: StyleProp<ViewStyle>;
  children: ReactNode;
};

/** A button that sinks under the finger and springs back. */
export function Tap({ onPress, style, children, ...rest }: TapProps) {
  const scale = useRef(new Animated.Value(1)).current;
  const to = (toValue: number) =>
    Animated.spring(scale, {
      toValue,
      tension: 220,
      friction: 7,
      useNativeDriver: native,
    }).start();
  return (
    <AnimatedPressable
      {...rest}
      onPressIn={() => to(0.95)}
      onPressOut={() => to(1)}
      onPress={(event) => {
        tick();
        onPress?.(event);
      }}
      style={[style, { transform: [{ scale }] }]}
    >
      {children}
    </AnimatedPressable>
  );
}
