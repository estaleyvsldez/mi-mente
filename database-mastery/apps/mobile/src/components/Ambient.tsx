import { LinearGradient } from 'expo-linear-gradient';
import { useEffect, useMemo, useState } from 'react';
import { AppState, StyleSheet, useWindowDimensions, View } from 'react-native';
import Animated, {
  cancelAnimation,
  Easing,
  useAnimatedStyle,
  useReducedMotion,
  useSharedValue,
  withDelay,
  withRepeat,
  withTiming,
} from 'react-native-reanimated';
import Svg, { Defs, Line, RadialGradient, Rect, Stop } from 'react-native-svg';

import { C } from '../theme';

/** Background: depth gradient, perspective grid and a soft light source. Static (no battery cost). */
export function Backdrop({ glowY = 0.18 }: { glowY?: number }) {
  const { width, height } = useWindowDimensions();
  const lines = useMemo(() => {
    const out: { x1: number; y1: number; x2: number; y2: number; o: number }[] = [];
    const horizon = height * 0.62;
    for (let i = -8; i <= 8; i++) out.push({ x1: width / 2 + i * 14, y1: horizon, x2: width / 2 + i * width * 0.22, y2: height, o: 0.18 });
    for (let k = 1; k <= 7; k++) {
      const y = horizon + (height - horizon) * Math.pow(k / 7, 1.8);
      out.push({ x1: 0, y1: y, x2: width, y2: y, o: 0.06 + 0.12 * (k / 7) });
    }
    return out;
  }, [width, height]);
  return (
    <View style={StyleSheet.absoluteFill} pointerEvents="none">
      <LinearGradient colors={[C.abyss, C.void, '#020409']} locations={[0, 0.55, 1]} style={StyleSheet.absoluteFill} />
      <Svg width={width} height={height} style={StyleSheet.absoluteFill}>
        <Defs>
          <RadialGradient id="glow" cx="50%" cy={`${glowY * 100}%`} r="60%">
            <Stop offset="0" stopColor={C.electric} stopOpacity={0.32} />
            <Stop offset="0.5" stopColor={C.electric} stopOpacity={0.06} />
            <Stop offset="1" stopColor={C.void} stopOpacity={0} />
          </RadialGradient>
        </Defs>
        <Rect x={0} y={0} width={width} height={height} fill="url(#glow)" />
        {lines.map((l, i) => (
          <Line key={i} {...l} stroke={C.cyan} strokeOpacity={l.o} strokeWidth={0.7} />
        ))}
      </Svg>
    </View>
  );
}

function Particle({ w, h, active, seed }: { w: number; h: number; active: boolean; seed: number }) {
  const y = useSharedValue(0);
  const conf = useMemo(() => {
    const r = (n: number) => ((Math.sin(seed * 9301 + n * 49297) + 1) / 2) % 1;
    return { x: r(1) * w, size: 1.5 + r(2) * 2.5, dur: 5000 + r(3) * 7000, delay: r(4) * 4000, long: r(5) > 0.7 };
  }, [w, seed]);
  useEffect(() => {
    if (!active) {
      cancelAnimation(y);
      return;
    }
    y.value = 0;
    y.value = withDelay(conf.delay, withRepeat(withTiming(1, { duration: conf.dur, easing: Easing.linear }), -1, false));
    return () => cancelAnimation(y);
  }, [active, conf, y]);
  const st = useAnimatedStyle(() => ({
    opacity: Math.sin(y.value * Math.PI) * 0.8,
    transform: [{ translateY: h * (1 - y.value) }],
  }));
  return (
    <Animated.View
      style={[
        { position: 'absolute', left: conf.x, top: 0, width: conf.size, height: conf.long ? conf.size * 6 : conf.size, borderRadius: 2 },
        { backgroundColor: conf.long ? C.electric : C.cyan },
        st,
      ]}
    />
  );
}

/**
 * Rising data particles. Count is capped; animation stops when `active` is false, when the app is in background and when
 * Reduce Motion is on (battery, see GAME_DESIGN_2 §10).
 */
export function Particles({ count = 12, active = true }: { count?: number; active?: boolean }) {
  const { width, height } = useWindowDimensions();
  const reduce = useReducedMotion();
  const [fg, setFg] = useState(AppState.currentState === 'active');
  useEffect(() => {
    const sub = AppState.addEventListener('change', (s) => setFg(s === 'active'));
    return () => sub.remove();
  }, []);
  if (reduce) return null;
  const run = active && fg;
  return (
    <View style={StyleSheet.absoluteFill} pointerEvents="none">
      {Array.from({ length: Math.min(count, 24) }, (_, i) => (
        <Particle key={i} seed={i + 1} w={width} h={height} active={run} />
      ))}
    </View>
  );
}
