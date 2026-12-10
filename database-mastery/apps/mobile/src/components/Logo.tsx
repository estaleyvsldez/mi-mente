import { useEffect } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Animated, {
  Easing,
  useAnimatedProps,
  useAnimatedStyle,
  useReducedMotion,
  useSharedValue,
  withDelay,
  withTiming,
} from 'react-native-reanimated';
import Svg, { Ellipse, G, Path } from 'react-native-svg';

import { C } from '../theme';

const APath = Animated.createAnimatedComponent(Path);
const LEN = 260;

/**
 * DATABASE MASTERY mark: a stacked-disk "database" cylinder drawn as a light trace, then the wordmark letter-by-letter.
 * `play` runs the entrance; otherwise it renders static (used in headers).
 */
export function Logo({ size = 96, play = false, delay = 0, wordmark = true }: { size?: number; play?: boolean; delay?: number; wordmark?: boolean }) {
  const reduce = useReducedMotion();
  const draw = useSharedValue(play && !reduce ? 0 : 1);
  const text = useSharedValue(play && !reduce ? 0 : 1);
  useEffect(() => {
    if (!play || reduce) return;
    draw.value = withDelay(delay, withTiming(1, { duration: 1100, easing: Easing.inOut(Easing.cubic) }));
    text.value = withDelay(delay + 700, withTiming(1, { duration: 700, easing: Easing.out(Easing.cubic) }));
  }, [play, reduce, delay, draw, text]);

  const stroke = useAnimatedProps(() => ({ strokeDashoffset: LEN * (1 - draw.value) }));
  const fill = useAnimatedStyle(() => ({ opacity: draw.value }));
  const word = useAnimatedStyle(() => ({ opacity: text.value, transform: [{ translateY: (1 - text.value) * 10 }] }));
  const spacing = useAnimatedStyle(() => ({ letterSpacing: 2 + 6 * text.value }));

  return (
    <View style={{ alignItems: 'center' }} accessible accessibilityLabel="DATABASE MASTERY">
      <View style={{ width: size, height: size }}>
        <Animated.View style={[StyleSheet.absoluteFill, fill]}>
          <Svg width={size} height={size} viewBox="0 0 100 100">
            <Ellipse cx={50} cy={24} rx={30} ry={10} fill={C.cyan} fillOpacity={0.18} />
            <Ellipse cx={50} cy={50} rx={30} ry={10} fill={C.electric} fillOpacity={0.14} />
            <Ellipse cx={50} cy={76} rx={30} ry={10} fill={C.electric} fillOpacity={0.1} />
          </Svg>
        </Animated.View>
        <Svg width={size} height={size} viewBox="0 0 100 100" style={StyleSheet.absoluteFill}>
          <G fill="none" strokeWidth={2.6} strokeLinecap="round">
            <APath d="M20 24 A30 10 0 1 0 80 24 A30 10 0 1 0 20 24 Z" stroke={C.cyan} strokeDasharray={LEN} animatedProps={stroke} />
            <APath d="M20 24 L20 76 A30 10 0 0 0 80 76 L80 24" stroke={C.electric} strokeDasharray={LEN} animatedProps={stroke} />
            <APath d="M20 50 A30 10 0 0 0 80 50" stroke={C.cyan} strokeOpacity={0.7} strokeDasharray={LEN} animatedProps={stroke} />
          </G>
        </Svg>
      </View>
      {wordmark && (
        <Animated.View style={[{ alignItems: 'center', marginTop: 14 }, word]}>
          <Animated.Text style={[styles.top, spacing]}>DATABASE</Animated.Text>
          <Text style={styles.bottom}>MASTERY</Text>
        </Animated.View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  top: { color: C.ice, fontSize: 28, fontWeight: '900' },
  bottom: { color: C.cyan, fontSize: 15, fontWeight: '700', letterSpacing: 10, marginTop: 2, textShadowColor: C.cyan, textShadowRadius: 12 },
});
