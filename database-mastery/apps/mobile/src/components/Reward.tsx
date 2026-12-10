import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, FadeInDown, useReducedMotion, ZoomIn } from 'react-native-reanimated';
import Svg, { Path } from 'react-native-svg';

import { C, S, T } from '../theme';
import { Icon } from './Icon';
import { Nova } from './Nova';

/** XP count-up with a burst of rays — the payoff moment after a lesson or mission. */
export function XpBurst({ xp, title }: { xp: number; title: string }) {
  const reduce = useReducedMotion();
  const [n, setN] = useState(reduce ? xp : 0);
  useEffect(() => {
    if (reduce) return;
    const t0 = Date.now();
    const id = setInterval(() => {
      const k = Math.min(1, (Date.now() - t0) / 900);
      setN(Math.round(xp * (1 - Math.pow(1 - k, 3))));
      if (k >= 1) clearInterval(id);
    }, 30);
    return () => clearInterval(id);
  }, [xp, reduce]);
  return (
    <View style={{ alignItems: 'center' }}>
      <Animated.View entering={ZoomIn.duration(500)} style={StyleSheet.absoluteFill}>
        <Svg width="100%" height="100%" viewBox="0 0 200 200">
          {Array.from({ length: 12 }, (_, i) => {
            const a = (i / 12) * Math.PI * 2;
            return <Path key={i} d={`M${100 + 34 * Math.cos(a)} ${100 + 34 * Math.sin(a)} L${100 + 96 * Math.cos(a + 0.08)} ${100 + 96 * Math.sin(a + 0.08)} L${100 + 96 * Math.cos(a - 0.08)} ${100 + 96 * Math.sin(a - 0.08)} Z`} fill={C.cyan} fillOpacity={0.12} />;
          })}
        </Svg>
      </Animated.View>
      <Nova size={110} expression="celebrate" />
      <Animated.Text entering={FadeInDown.delay(200)} style={styles.xp} testID="xp-gain">
        +{n} XP
      </Animated.Text>
      <Animated.Text entering={FadeIn.delay(400)} style={[T.heading, { textAlign: 'center' }]}>
        {title}
      </Animated.Text>
    </View>
  );
}

export function AchievementToast({ title, delay = 0 }: { title: string; delay?: number }) {
  return (
    <Animated.View entering={FadeInDown.delay(delay).springify().damping(14)} style={styles.toast} accessibilityLiveRegion="polite">
      <Icon name="trophy" color={C.warning} />
      <View style={{ flex: 1 }}>
        <Text style={[T.label, { color: C.warning }]}>LOGRO DESBLOQUEADO</Text>
        <Text style={[T.body, { fontWeight: '700' }]}>{title}</Text>
      </View>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  xp: { color: C.cyan, fontSize: 44, fontWeight: '900', marginTop: S.md, textShadowColor: C.cyan, textShadowRadius: 16 },
  toast: { flexDirection: 'row', alignItems: 'center', gap: S.md, padding: S.md, borderRadius: 14, borderWidth: 1, borderColor: 'rgba(255,196,92,0.5)', backgroundColor: 'rgba(255,196,92,0.1)' },
});
