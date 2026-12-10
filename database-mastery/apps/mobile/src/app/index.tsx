import { useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, FadeOut, useReducedMotion } from 'react-native-reanimated';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Backdrop, Particles } from '../components/Ambient';
import { Logo } from '../components/Logo';
import { Nova } from '../components/Nova';
import { warmUp } from '../api/demo/local';
import { useSession } from '../state/session';
import { C, S, T } from '../theme';

/**
 * Animated splash (GAME_DESIGN_2 §2): light-trace logo → particles → NOVA materialises and greets → transition.
 * About 3.2 s, skippable with a tap. Waits for the session restore so it never routes on stale state.
 */
export default function Splash() {
  const router = useRouter();
  const { ready, signedIn, profile } = useSession();
  const reduce = useReducedMotion();
  const [phase, setPhase] = useState(0); // 0 logo, 1 nova, 2 done
  const left = useRef(false);

  useEffect(() => {
    warmUp();
    const t1 = setTimeout(() => setPhase(1), reduce ? 200 : 1500);
    const t2 = setTimeout(() => setPhase(2), reduce ? 600 : 3200);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
    };
  }, [reduce]);

  const go = () => {
    if (!ready || left.current) return;
    left.current = true;
    if (!signedIn) router.replace('/login');
    else if (profile && !profile.user.onboarded) router.replace('/onboarding');
    else router.replace('/hq');
  };

  useEffect(() => {
    if (phase === 2 && ready) go();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase, ready]);

  return (
    <Pressable style={{ flex: 1 }} onPress={() => setPhase(2)} accessibilityLabel="Toca para saltar la introducción" testID="splash">
      <Backdrop glowY={0.4} />
      <Particles count={18} />
      <SafeAreaView style={styles.center}>
        <Logo size={110} play />
        <View style={styles.novaSlot}>
          {phase >= 1 && (
            <Animated.View entering={FadeIn.duration(400)} exiting={FadeOut} style={{ alignItems: 'center', gap: S.sm }}>
              <Nova size={84} expression="happy" materialize talking={phase === 1} />
              <Text style={[T.small, { color: C.ice, textAlign: 'center' }]}>Soy NOVA. Seré tu instructora en el centro de ingeniería.</Text>
            </Animated.View>
          )}
        </View>
        <Text style={styles.skip}>{ready ? 'Toca para continuar' : 'Conectando…'}</Text>
      </SafeAreaView>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: S.xl },
  novaSlot: { height: 170, marginTop: S.xxl, justifyContent: 'center' },
  skip: { position: 'absolute', bottom: 48, color: C.dim, fontSize: 12, letterSpacing: 1 },
});
