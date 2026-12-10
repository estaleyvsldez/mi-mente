import * as Haptics from 'expo-haptics';
import { LinearGradient } from 'expo-linear-gradient';
import { useEffect, useState, type ReactNode } from 'react';
import { ActivityIndicator, Platform, Pressable, StyleSheet, Text, View, type StyleProp, type ViewStyle } from 'react-native';
import Animated, { useAnimatedStyle, useReducedMotion, useSharedValue, withSpring, withTiming } from 'react-native-reanimated';

import type { Expression } from '../api/types';
import { C, glow, M, R, S, T } from '../theme';
import { Nova } from './Nova';

export const haptic = {
  tap: () => Platform.OS !== 'web' && Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {}),
  ok: () => Platform.OS !== 'web' && Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success).catch(() => {}),
  warn: () => Platform.OS !== 'web' && Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning).catch(() => {}),
};

type BtnProps = {
  label: string;
  onPress?: () => void;
  variant?: 'primary' | 'secondary' | 'ghost' | 'success';
  loading?: boolean;
  disabled?: boolean;
  icon?: ReactNode;
  style?: StyleProp<ViewStyle>;
  testID?: string;
  small?: boolean;
};

/** Primary call-to-action: spring press, haptic tap, gradient + glow for primary. */
export function GlowButton({ label, onPress, variant = 'primary', loading, disabled, icon, style, testID, small }: BtnProps) {
  const s = useSharedValue(1);
  const a = useAnimatedStyle(() => ({ transform: [{ scale: s.value }] }));
  const off = disabled || loading;
  const primary = variant === 'primary' || variant === 'success';
  const colors: [string, string] = variant === 'success' ? ['#2BD48F', '#15A66F'] : [C.cyan, C.electric];
  return (
    <Animated.View style={[a, { borderRadius: R.button }, primary && !off ? glow(variant === 'success' ? C.success : C.cyan, 18, 0.5) : null, style]}>
      <Pressable
        testID={testID}
        accessibilityRole="button"
        accessibilityLabel={label}
        accessibilityState={{ disabled: !!off, busy: !!loading }}
        disabled={off}
        onPressIn={() => (s.value = withSpring(0.96, M.spring))}
        onPressOut={() => (s.value = withSpring(1, M.spring))}
        onPress={() => {
          haptic.tap();
          onPress?.();
        }}
        style={[styles.btn, small && styles.btnSmall, !primary && styles[variant as 'secondary' | 'ghost'], off && { opacity: 0.5 }]}
      >
        {primary && <LinearGradient colors={colors} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={[StyleSheet.absoluteFill, { borderRadius: R.button }]} />}
        {loading ? (
          <ActivityIndicator color={primary ? C.void : C.cyan} />
        ) : (
          <View style={styles.btnRow}>
            {icon}
            <Text style={[styles.btnText, small && { fontSize: 14 }, primary ? { color: '#021018' } : { color: variant === 'ghost' ? C.mist : C.ice }]}>{label}</Text>
          </View>
        )}
      </Pressable>
    </Animated.View>
  );
}

export function Glass({ children, style, accent, testID }: { children: ReactNode; style?: StyleProp<ViewStyle>; accent?: string; testID?: string }) {
  return (
    <View testID={testID} style={[styles.glass, accent ? { borderColor: accent + '66' } : null, style]}>
      <LinearGradient colors={['rgba(63,224,255,0.07)', 'rgba(47,123,255,0.02)']} style={[StyleSheet.absoluteFill, { borderRadius: R.card }]} />
      {children}
    </View>
  );
}

export function Chip({ label, color = C.cyan, filled }: { label: string; color?: string; filled?: boolean }) {
  return (
    <View style={[styles.chip, { borderColor: color + '77', backgroundColor: filled ? color + '26' : 'transparent' }]}>
      <Text style={[styles.chipText, { color }]}>{label}</Text>
    </View>
  );
}

/** Animated progress bar with an optional target marker (e.g. the 90 % mastery threshold). */
export function Progress({ value, color = C.cyan, target, height = 8 }: { value: number; color?: string; target?: number; height?: number }) {
  const w = useSharedValue(0);
  const reduce = useReducedMotion();
  useEffect(() => {
    w.value = reduce ? value : withTiming(value, { duration: M.slow, easing: M.out });
  }, [value, reduce, w]);
  const st = useAnimatedStyle(() => ({ width: `${Math.max(0, Math.min(1, w.value)) * 100}%` }));
  return (
    <View style={[styles.track, { height, borderRadius: height }]} accessibilityRole="progressbar" accessibilityValue={{ now: Math.round(value * 100), min: 0, max: 100 }}>
      <Animated.View style={[{ height, borderRadius: height, backgroundColor: color }, glow(color, 8, 0.6), st]} />
      {target != null && <View style={[styles.target, { left: `${target * 100}%`, height: height + 6 }]} />}
    </View>
  );
}

/** NOVA speaking: avatar + glass bubble with a typewriter reveal (tap to finish). */
export function NovaSays({
  text,
  expression = 'neutral',
  size = 72,
  onDone,
  testID,
}: {
  text: string;
  expression?: Expression;
  size?: number;
  onDone?: () => void;
  testID?: string;
}) {
  const reduce = useReducedMotion();
  const [n, setN] = useState(reduce ? text.length : 0);
  useEffect(() => {
    if (reduce) {
      setN(text.length);
      onDone?.();
      return;
    }
    setN(0);
    let i = 0;
    const id = setInterval(() => {
      i += 2;
      setN(i);
      if (i >= text.length) {
        clearInterval(id);
        onDone?.();
      }
    }, 28);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text, reduce]);
  const talking = n < text.length;
  return (
    <Pressable onPress={() => setN(text.length)} style={styles.says} testID={testID} accessibilityRole="text" accessibilityLabel={`NOVA dice: ${text}`}>
      <Nova size={size} expression={talking ? 'explain' : expression} talking={talking} />
      <Glass style={styles.bubble}>
        <Text style={styles.novaName}>NOVA</Text>
        <Text style={T.body}>
          {text.slice(0, n)}
          <Text style={{ color: 'transparent' }}>{text.slice(n)}</Text>
        </Text>
      </Glass>
    </Pressable>
  );
}

export function SectionTitle({ children, right }: { children: string; right?: ReactNode }) {
  return (
    <View style={styles.section}>
      <Text style={T.heading}>{children}</Text>
      {right}
    </View>
  );
}

const styles = StyleSheet.create({
  btn: { minHeight: 52, borderRadius: R.button, paddingHorizontal: S.xl, justifyContent: 'center', alignItems: 'center', overflow: 'hidden' },
  btnSmall: { minHeight: 44, paddingHorizontal: S.lg },
  btnRow: { flexDirection: 'row', alignItems: 'center', gap: S.sm },
  btnText: { fontSize: 16, fontWeight: '700', letterSpacing: 0.2 },
  secondary: { borderWidth: 1, borderColor: C.edgeStrong, backgroundColor: 'rgba(63,224,255,0.06)' },
  ghost: { backgroundColor: 'transparent' },
  glass: { borderRadius: R.card, borderWidth: 1, borderColor: C.edge, backgroundColor: C.panel, padding: S.lg, overflow: 'hidden' },
  chip: { borderWidth: 1, borderRadius: R.chip, paddingHorizontal: 10, paddingVertical: 3, alignSelf: 'flex-start' },
  chipText: { fontSize: 12, fontWeight: '700', letterSpacing: 0.3 },
  track: { backgroundColor: 'rgba(143,166,200,0.16)', overflow: 'visible', justifyContent: 'center' },
  target: { position: 'absolute', width: 2, backgroundColor: C.ice, opacity: 0.8, top: -3 },
  says: { flexDirection: 'row', alignItems: 'flex-start', gap: S.md },
  bubble: { flex: 1, paddingVertical: S.md, borderTopLeftRadius: 6 },
  novaName: { ...T.label, color: C.cyan, letterSpacing: 1.5, marginBottom: 2 },
  section: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: S.xl, marginBottom: S.md },
});
