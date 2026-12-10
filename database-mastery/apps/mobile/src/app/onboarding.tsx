import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, FadeInRight, FadeOutLeft } from 'react-native-reanimated';
import { SafeAreaView } from 'react-native-safe-area-context';
import Svg, { Circle, Line, Path, Rect } from 'react-native-svg';

import { api, engineName } from '../api/client';
import type { Expression } from '../api/types';
import { Backdrop } from '../components/Ambient';
import { GlowButton, NovaSays } from '../components/ui';
import { useSession } from '../state/session';
import { C, S, T } from '../theme';

/** First-run navigation tutorial: NOVA walks through the four areas of the HQ before the first lesson. */
type Slide = { title: string; text: string; expression: Expression; art: 'hq' | 'map' | 'lab' | 'profile' };
// A function, not a constant: the labs slide names the engine, which the demo only knows once it has started.
const slides = (): Slide[] => [
  {
    title: 'HQ · tu centro de mando',
    text: 'Aquí verás siempre cuál es tu siguiente paso. Si no sabes qué hacer, vuelve al HQ y toca «Continuar».',
    expression: 'happy',
    art: 'hq',
  },
  {
    title: 'Mapa · tu carrera',
    text: 'Cada distrito es una especialidad. Empiezas en SQL City. Las zonas grises se abren cuando demuestras dominio, no solo por acumular puntos.',
    expression: 'explain',
    art: 'map',
  },
  {
    title: `Labs · ${engineName()} de verdad`,
    text: `Cada laboratorio es una base de datos ${engineName()} real, aislada solo para ti. Puedes romperla sin miedo: se restaura con un toque.`,
    expression: 'explain',
    art: 'lab',
  },
  {
    title: 'Perfil · tu dominio',
    text: 'Aquí ves tu rango y cuánto dominas cada competencia. Para avanzar necesitas un 90 % de dominio y resolver sin pistas.',
    expression: 'thinking',
    art: 'profile',
  },
];

function Art({ kind }: { kind: Slide['art'] }) {
  const s = 200;
  return (
    <Svg width={s} height={140} viewBox="0 0 200 140">
      {kind === 'hq' && (
        <>
          <Rect x={20} y={20} width={160} height={44} rx={10} fill={C.electric} fillOpacity={0.25} stroke={C.cyan} />
          <Rect x={20} y={74} width={74} height={46} rx={10} fill={C.cyan} fillOpacity={0.12} stroke={C.edgeStrong} />
          <Rect x={106} y={74} width={74} height={46} rx={10} fill={C.cyan} fillOpacity={0.12} stroke={C.edgeStrong} />
          <Path d="M150 42 l10 0 l-5 -6 M160 42 l-5 6" stroke={C.ice} strokeWidth={2} />
          <Rect x={32} y={34} width={90} height={6} rx={3} fill={C.ice} fillOpacity={0.8} />
          <Rect x={32} y={46} width={56} height={5} rx={2.5} fill={C.mist} />
        </>
      )}
      {kind === 'map' && (
        <>
          <Path d="M30 110 C 60 60, 110 120, 140 70 S 175 30, 180 25" stroke={C.cyan} strokeWidth={2} strokeDasharray="4 6" fill="none" />
          <Circle cx={30} cy={110} r={11} fill={C.success} />
          <Circle cx={88} cy={92} r={11} fill={C.cyan} />
          <Circle cx={140} cy={70} r={11} fill={C.deep} stroke={C.dim} strokeWidth={2} />
          <Circle cx={180} cy={25} r={11} fill={C.deep} stroke={C.dim} strokeWidth={2} />
          <Path d="M136 70 l3 3 l6 -6" stroke={C.dim} strokeWidth={2} fill="none" />
        </>
      )}
      {kind === 'lab' && (
        <>
          <Rect x={20} y={16} width={160} height={108} rx={12} fill={C.void} stroke={C.edgeStrong} />
          <Rect x={34} y={32} width={40} height={6} rx={3} fill={C.violet} />
          <Rect x={80} y={32} width={70} height={6} rx={3} fill={C.ice} />
          <Rect x={34} y={46} width={30} height={6} rx={3} fill={C.violet} />
          <Rect x={70} y={46} width={50} height={6} rx={3} fill={C.success} />
          {[0, 1, 2].map((i) => (
            <Line key={i} x1={34} x2={166} y1={74 + i * 16} y2={74 + i * 16} stroke={C.edge} />
          ))}
          <Rect x={34} y={78} width={46} height={6} rx={3} fill={C.mist} />
          <Rect x={34} y={94} width={60} height={6} rx={3} fill={C.mist} />
        </>
      )}
      {kind === 'profile' && (
        <>
          <Circle cx={60} cy={70} r={40} stroke={C.edge} strokeWidth={8} fill="none" />
          <Path d="M60 30 A40 40 0 1 1 22 82" stroke={C.cyan} strokeWidth={8} fill="none" strokeLinecap="round" />
          <Rect x={116} y={40} width={64} height={8} rx={4} fill={C.edge} />
          <Rect x={116} y={40} width={58} height={8} rx={4} fill={C.success} />
          <Rect x={116} y={66} width={64} height={8} rx={4} fill={C.edge} />
          <Rect x={116} y={66} width={30} height={8} rx={4} fill={C.cyan} />
          <Line x1={174} x2={174} y1={34} y2={80} stroke={C.ice} strokeWidth={2} />
        </>
      )}
    </Svg>
  );
}

export default function Onboarding() {
  const router = useRouter();
  const { reload } = useSession();
  const [i, setI] = useState(0);
  const [busy, setBusy] = useState(false);
  const s = slides()[i];
  const last = i === slides().length - 1;

  const finish = async () => {
    setBusy(true);
    try {
      await api.onboarded();
      await reload();
    } finally {
      setBusy(false);
      router.replace('/hq');
    }
  };

  return (
    <View style={{ flex: 1 }}>
      <Backdrop glowY={0.3} />
      <SafeAreaView style={styles.wrap}>
        <View style={styles.dots} accessibilityLabel={`Paso ${i + 1} de ${slides().length}`}>
          {slides().map((_, k) => (
            <View key={k} style={[styles.dot, k === i && styles.dotOn, k < i && { backgroundColor: C.electric }]} />
          ))}
        </View>
        <Animated.View key={i} entering={FadeInRight.duration(320)} exiting={FadeOutLeft.duration(200)} style={styles.slide}>
          <Animated.View entering={FadeIn.delay(120)} style={styles.art}>
            <Art kind={s.art} />
          </Animated.View>
          <Text style={[T.title, { textAlign: 'center' }]}>{s.title}</Text>
          <NovaSays text={s.text} expression={s.expression} size={64} />
        </Animated.View>
        <View style={styles.bottom}>
          {i > 0 && <GlowButton label="Atrás" variant="ghost" onPress={() => setI(i - 1)} small />}
          <GlowButton label={last ? 'Empezar mi carrera' : 'Siguiente'} onPress={() => (last ? finish() : setI(i + 1))} loading={busy} style={{ flex: 1 }} testID="onb-next" />
        </View>
      </SafeAreaView>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flex: 1, padding: S.xl },
  dots: { flexDirection: 'row', gap: 6, justifyContent: 'center', marginTop: S.md },
  dot: { width: 8, height: 8, borderRadius: 4, backgroundColor: C.edge },
  dotOn: { width: 24, backgroundColor: C.cyan },
  slide: { flex: 1, justifyContent: 'center', gap: S.xl },
  art: { alignItems: 'center' },
  bottom: { flexDirection: 'row', gap: S.md, alignItems: 'center' },
});
