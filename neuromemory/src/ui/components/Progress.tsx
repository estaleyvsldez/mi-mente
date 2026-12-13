import { useEffect } from 'react';
import { View } from 'react-native';
import Animated, { Easing, useAnimatedProps, useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import Svg, { Circle } from 'react-native-svg';
import { useAppStore } from '../../store/appStore';
import { useTheme } from '../theme/ThemeContext';

const AnimatedCircle = Animated.createAnimatedComponent(Circle);

export function useAnimationsEnabled(): boolean {
  return useAppStore((s) => s.settings.animations);
}

/** Anillo de progreso (0..1). */
export function ProgressRing({
  value,
  size = 64,
  stroke = 7,
  color,
  track,
  children,
}: {
  value: number;
  size?: number;
  stroke?: number;
  color?: string;
  track?: string;
  children?: React.ReactNode;
}) {
  const t = useTheme();
  const animations = useAnimationsEnabled();
  const r = (size - stroke) / 2;
  const circumference = 2 * Math.PI * r;
  const progress = useSharedValue(0);
  useEffect(() => {
    const v = Math.max(0, Math.min(1, value));
    progress.value = animations ? withTiming(v, { duration: 700, easing: Easing.out(Easing.cubic) }) : v;
  }, [value, animations, progress]);
  const animatedProps = useAnimatedProps(() => ({ strokeDashoffset: circumference * (1 - progress.value) }));
  return (
    <View
      style={{ width: size, height: size, alignItems: 'center', justifyContent: 'center' }}
      accessibilityRole="progressbar"
      accessibilityValue={{ min: 0, max: 100, now: Math.round(value * 100) }}
    >
      <Svg width={size} height={size} style={{ position: 'absolute', transform: [{ rotate: '-90deg' }] }}>
        <Circle cx={size / 2} cy={size / 2} r={r} stroke={track ?? t.surfaceAlt} strokeWidth={stroke} fill="none" />
        <AnimatedCircle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke={color ?? t.accent}
          strokeWidth={stroke}
          fill="none"
          strokeLinecap="round"
          strokeDasharray={`${circumference} ${circumference}`}
          animatedProps={animatedProps}
        />
      </Svg>
      {children}
    </View>
  );
}

/** Barra de progreso horizontal (0..1). */
export function ProgressBar({ value, color, height = 6, track }: { value: number; color?: string; height?: number; track?: string }) {
  const t = useTheme();
  const animations = useAnimationsEnabled();
  const w = useSharedValue(0);
  useEffect(() => {
    const v = Math.max(0, Math.min(1, value));
    w.value = animations ? withTiming(v, { duration: 500, easing: Easing.out(Easing.cubic) }) : v;
  }, [value, animations, w]);
  const style = useAnimatedStyle(() => ({ width: `${w.value * 100}%` }));
  return (
    <View
      style={{ height, borderRadius: height, backgroundColor: track ?? t.surfaceAlt, overflow: 'hidden' }}
      accessibilityRole="progressbar"
      accessibilityValue={{ min: 0, max: 100, now: Math.round(value * 100) }}
    >
      <Animated.View style={[{ height, borderRadius: height, backgroundColor: color ?? t.accent }, style]} />
    </View>
  );
}

/** Barra que se vacía linealmente durante `durationMs` (cuenta atrás visual). */
export function CountdownBar({ durationMs, color, running, height = 4 }: { durationMs: number; color?: string; running: boolean; height?: number }) {
  const t = useTheme();
  const w = useSharedValue(1);
  useEffect(() => {
    if (running) {
      w.value = 1;
      w.value = withTiming(0, { duration: durationMs, easing: Easing.linear });
    }
  }, [durationMs, running, w]);
  const style = useAnimatedStyle(() => ({ width: `${w.value * 100}%` }));
  return (
    <View style={{ height, borderRadius: height, backgroundColor: t.surfaceAlt, overflow: 'hidden' }} accessibilityElementsHidden>
      <Animated.View style={[{ height, backgroundColor: color ?? t.accent, borderRadius: height }, style]} />
    </View>
  );
}
