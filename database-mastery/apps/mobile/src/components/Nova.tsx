import { useEffect, useMemo } from 'react';
import { StyleSheet, View } from 'react-native';
import Animated, {
  cancelAnimation,
  Easing,
  useAnimatedStyle,
  useReducedMotion,
  useSharedValue,
  withDelay,
  withRepeat,
  withSequence,
  withSpring,
  withTiming,
} from 'react-native-reanimated';
import Svg, { Circle, Defs, Ellipse, Path, RadialGradient, Stop } from 'react-native-svg';

import type { Expression } from '../api/types';
import { C } from '../theme';

/**
 * NOVA — holographic instructor. 100 % vector (SVG + Reanimated): breathing, blinking, talking, orbiting rings and
 * six expressions. Respects "Reduce Motion". See docs/GAME_DESIGN_2.md §3.
 */
type Props = { size?: number; expression?: Expression; talking?: boolean; materialize?: boolean };

const HEX = (() => {
  const pts = Array.from({ length: 6 }, (_, i) => {
    const a = (Math.PI / 3) * i - Math.PI / 2;
    return `${50 + 31 * Math.cos(a)},${50 + 31 * Math.sin(a)}`;
  });
  return `M${pts.join('L')}Z`;
})();

const tint = (e: Expression) => (e === 'concerned' ? C.warning : e === 'celebrate' ? '#7CFFEA' : C.cyan);

function Eyes({ e, color }: { e: Expression; color: string }) {
  switch (e) {
    case 'happy':
    case 'celebrate':
      return (
        <>
          <Path d="M35 47 Q40 40 45 47" stroke={color} strokeWidth={3.4} fill="none" strokeLinecap="round" />
          <Path d="M55 47 Q60 40 65 47" stroke={color} strokeWidth={3.4} fill="none" strokeLinecap="round" />
        </>
      );
    case 'thinking':
      return (
        <>
          <Ellipse cx={40} cy={45} rx={3.2} ry={5.2} fill={color} />
          <Path d="M55 45 L65 43" stroke={color} strokeWidth={3.4} strokeLinecap="round" />
        </>
      );
    case 'concerned':
      return (
        <>
          <Ellipse cx={40} cy={46} rx={3} ry={4.6} fill={color} />
          <Ellipse cx={60} cy={46} rx={3} ry={4.6} fill={color} />
          <Path d="M35 38 L44 41 M65 38 L56 41" stroke={color} strokeWidth={2.4} strokeLinecap="round" />
        </>
      );
    default:
      return (
        <>
          <Ellipse cx={40} cy={45} rx={3.2} ry={5.6} fill={color} />
          <Ellipse cx={60} cy={45} rx={3.2} ry={5.6} fill={color} />
        </>
      );
  }
}

function Mouth({ e, color }: { e: Expression; color: string }) {
  switch (e) {
    case 'happy':
      return <Path d="M41 58 Q50 66 59 58" stroke={color} strokeWidth={3} fill="none" strokeLinecap="round" />;
    case 'celebrate':
      return <Path d="M40 57 Q50 70 60 57 Z" fill={color} />;
    case 'thinking':
      return <Path d="M47 61 L57 59" stroke={color} strokeWidth={3} strokeLinecap="round" />;
    case 'concerned':
      return <Path d="M42 63 Q50 58 58 63" stroke={color} strokeWidth={3} fill="none" strokeLinecap="round" />;
    case 'explain':
      return <Ellipse cx={50} cy={60} rx={5} ry={3} fill={color} />;
    default:
      return <Path d="M43 60 L57 60" stroke={color} strokeWidth={3} strokeLinecap="round" />;
  }
}

export function Nova({ size = 120, expression = 'neutral', talking = false, materialize = false }: Props) {
  const reduce = useReducedMotion();
  const breathe = useSharedValue(1);
  const spin = useSharedValue(0);
  const blink = useSharedValue(1);
  const talk = useSharedValue(1);
  const appear = useSharedValue(materialize ? 0 : 1);
  const pop = useSharedValue(1);
  const color = tint(expression);

  useEffect(() => {
    if (materialize) appear.value = withTiming(1, { duration: reduce ? 150 : 900, easing: Easing.out(Easing.cubic) });
    if (reduce) return;
    breathe.value = withRepeat(withTiming(1.035, { duration: 1200, easing: Easing.inOut(Easing.sin) }), -1, true);
    spin.value = withRepeat(withTiming(360, { duration: 14000, easing: Easing.linear }), -1, false);
    const loop = () =>
      withDelay(2600 + Math.random() * 2600, withSequence(withTiming(0.1, { duration: 80 }), withTiming(1, { duration: 120 })));
    blink.value = withRepeat(loop(), -1, false);
    return () => {
      cancelAnimation(breathe);
      cancelAnimation(spin);
      cancelAnimation(blink);
    };
  }, [reduce, materialize, appear, breathe, spin, blink]);

  useEffect(() => {
    if (talking && !reduce) talk.value = withRepeat(withSequence(withTiming(1.7, { duration: 110 }), withTiming(0.8, { duration: 130 })), -1, true);
    else {
      cancelAnimation(talk);
      talk.value = withTiming(1, { duration: 120 });
    }
  }, [talking, reduce, talk]);

  useEffect(() => {
    if (reduce) return;
    pop.value = withSequence(withTiming(expression === 'celebrate' ? 1.14 : 1.06, { duration: 140 }), withSpring(1, { damping: 9 }));
  }, [expression, reduce, pop]);

  const body = useAnimatedStyle(() => ({
    opacity: appear.value,
    transform: [{ scale: breathe.value * pop.value * (0.85 + 0.15 * appear.value) }, { translateY: (1 - appear.value) * 14 }],
  }));
  const ringA = useAnimatedStyle(() => ({ transform: [{ rotate: `${spin.value}deg` }] }));
  const ringB = useAnimatedStyle(() => ({ transform: [{ rotate: `${-spin.value * 1.6}deg` }] }));
  const eyes = useAnimatedStyle(() => ({ transform: [{ scaleY: blink.value }] }));
  const mouth = useAnimatedStyle(() => ({ transform: [{ scaleY: talk.value }] }));
  const scan = useAnimatedStyle(() => ({ opacity: 1 - appear.value, transform: [{ translateY: (appear.value - 0.5) * size }] }));

  const sparks = useMemo(() => Array.from({ length: 8 }, (_, i) => (Math.PI / 4) * i), []);
  const s = size;
  return (
    <Animated.View style={[{ width: s, height: s }, body]} accessible accessibilityLabel={`NOVA, instructora, expresión ${expression}`}>
      <Animated.View style={[StyleSheet.absoluteFill, ringA]}>
        <Svg width={s} height={s} viewBox="0 0 100 100">
          <Circle cx={50} cy={50} r={46} stroke={color} strokeOpacity={0.55} strokeWidth={1.2} fill="none" strokeDasharray="22 10 4 10" />
        </Svg>
      </Animated.View>
      <Animated.View style={[StyleSheet.absoluteFill, ringB]}>
        <Svg width={s} height={s} viewBox="0 0 100 100">
          <Circle cx={50} cy={50} r={40} stroke={C.electric} strokeOpacity={0.7} strokeWidth={1.6} fill="none" strokeDasharray="6 14" />
        </Svg>
      </Animated.View>
      <Svg width={s} height={s} viewBox="0 0 100 100" style={StyleSheet.absoluteFill}>
        <Defs>
          <RadialGradient id="core" cx="50%" cy="42%" r="60%">
            <Stop offset="0" stopColor={color} stopOpacity={0.55} />
            <Stop offset="0.6" stopColor={C.electric} stopOpacity={0.35} />
            <Stop offset="1" stopColor={C.abyss} stopOpacity={0.9} />
          </RadialGradient>
        </Defs>
        <Circle cx={50} cy={50} r={36} fill={color} opacity={0.08} />
        <Path d={HEX} fill="url(#core)" stroke={color} strokeWidth={1.6} strokeLinejoin="round" />
        <Path d="M30 40 L70 40" stroke={color} strokeOpacity={0.12} strokeWidth={0.8} />
        <Path d="M28 52 L72 52" stroke={color} strokeOpacity={0.12} strokeWidth={0.8} />
        {expression === 'celebrate' &&
          sparks.map((a, i) => <Circle key={i} cx={50 + 44 * Math.cos(a)} cy={50 + 44 * Math.sin(a)} r={1.8} fill={color} />)}
      </Svg>
      <Animated.View style={[StyleSheet.absoluteFill, eyes]}>
        <Svg width={s} height={s} viewBox="0 0 100 100">
          <Eyes e={expression} color={C.ice} />
        </Svg>
      </Animated.View>
      <Animated.View style={[StyleSheet.absoluteFill, { transformOrigin: `50% ${0.6 * s}px` } as object, mouth]}>
        <Svg width={s} height={s} viewBox="0 0 100 100">
          <Mouth e={expression} color={C.ice} />
        </Svg>
      </Animated.View>
      {materialize && (
        <Animated.View pointerEvents="none" style={[styles.scan, { width: s }, scan]}>
          <View style={[styles.scanLine, { backgroundColor: color }]} />
        </Animated.View>
      )}
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  scan: { position: 'absolute', top: '50%', height: 2, alignItems: 'center' },
  scanLine: { width: '90%', height: 2, borderRadius: 2, opacity: 0.8 },
});
