import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, {
  cancelAnimation,
  Easing,
  FadeIn,
  FadeInDown,
  useAnimatedStyle,
  useReducedMotion,
  useSharedValue,
  withRepeat,
  withTiming,
  ZoomIn,
} from 'react-native-reanimated';
import { SafeAreaView } from 'react-native-safe-area-context';
import Svg, { Path } from 'react-native-svg';

import { api, errorText } from '../../api/client';
import type { GameMap, MapNode, Territory } from '../../api/types';
import { Backdrop } from '../../components/Ambient';
import { Icon } from '../../components/Icon';
import { Chip, Glass, GlowButton, haptic, NovaSays, Progress } from '../../components/ui';
import { openNode } from '../../state/nav';
import { C, glow, S, T } from '../../theme';

// Remembers node states between visits so a newly opened node plays its unlock animation once.
const seen = new Map<string, string>();

const NODE = 64;
const ROW = 108;
const xFor = (i: number, w: number) => (i % 2 === 0 ? w * 0.27 : w * 0.73) - NODE / 2;

function NodeBubble({ n, accent, onPress, fresh }: { n: MapNode; accent: string; onPress: () => void; fresh: boolean }) {
  const reduce = useReducedMotion();
  const pulse = useSharedValue(0);
  useEffect(() => {
    if (n.state !== 'available' || reduce) return;
    pulse.value = withRepeat(withTiming(1, { duration: 1600, easing: Easing.out(Easing.quad) }), -1, false);
    return () => cancelAnimation(pulse);
  }, [n.state, reduce, pulse]);
  const ring = useAnimatedStyle(() => ({ opacity: 0.7 * (1 - pulse.value), transform: [{ scale: 1 + 0.5 * pulse.value }] }));
  const done = n.state === 'completed' || n.state === 'mastered';
  const color = n.state === 'locked' || n.state === 'building' ? C.dim : done ? C.success : accent;
  const icon = n.state === 'locked' ? 'lock' : done ? 'check' : n.kind === 'mission' ? 'mission' : n.kind === 'exam' ? 'exam' : 'lesson';
  const Wrapper = fresh ? Animated.View : View;
  return (
    <Wrapper {...(fresh ? { entering: ZoomIn.springify().damping(10) } : {})} style={{ alignItems: 'center', width: 150 }}>
      <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={`${n.title}. ${stateLabel(n.state)}`} testID={`node-${n.id}`} hitSlop={8}>
        {n.state === 'available' && <Animated.View style={[styles.ring, { borderColor: accent }, ring]} />}
        <View
          style={[
            styles.node,
            { borderColor: color, backgroundColor: n.state === 'available' ? '#0E3550' : done ? '#0C3236' : C.deep },
            n.state === 'available' && glow(accent, 18, 0.6),
          ]}
        >
          <Icon name={icon} color={n.state === 'available' ? C.ice : color} size={26} />
        </View>
      </Pressable>
      <Text style={[styles.nodeTitle, { color: n.state === 'locked' || n.state === 'building' ? C.mist : C.ice }]} numberOfLines={2}>
        {n.title}
      </Text>
      <Text style={styles.nodeSub}>{n.best_grade ? `Mejor nota ${n.best_grade}` : stateLabel(n.state)}</Text>
    </Wrapper>
  );
}

const stateLabel = (s: MapNode['state']) =>
  ({ locked: 'Bloqueado', available: 'Disponible', building: 'En construcción', completed: 'Completado', mastered: 'Dominado' })[s];

function TerritoryPath({ t, width, onNode }: { t: Territory; width: number; onNode: (n: MapNode) => void }) {
  const pts = t.nodes.map((_, i) => ({ x: xFor(i, width) + NODE / 2, y: i * ROW + NODE / 2 }));
  const d = pts.reduce((acc, p, i) => {
    if (i === 0) return `M${p.x} ${p.y}`;
    const q = pts[i - 1];
    return `${acc} C${q.x} ${q.y + ROW * 0.55}, ${p.x} ${p.y - ROW * 0.55}, ${p.x} ${p.y}`;
  }, '');
  const fresh = (n: MapNode) => {
    const prev = seen.get(n.id);
    seen.set(n.id, n.state);
    return prev !== undefined && prev !== n.state && n.state !== 'locked';
  };
  return (
    <View style={{ height: t.nodes.length * ROW, width }}>
      <Svg width={width} height={t.nodes.length * ROW} style={StyleSheet.absoluteFill}>
        <Path d={d} stroke={t.accent} strokeOpacity={0.35} strokeWidth={3} strokeDasharray="2 9" strokeLinecap="round" fill="none" />
      </Svg>
      {t.nodes.map((n, i) => (
        <View key={n.id} style={{ position: 'absolute', top: i * ROW, left: xFor(i, width) + NODE / 2 - 75 }}>
          <NodeBubble n={n} accent={t.accent} onPress={() => onNode(n)} fresh={fresh(n)} />
        </View>
      ))}
    </View>
  );
}

export default function MapScreen() {
  const router = useRouter();
  const [map, setMap] = useState<GameMap | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [sel, setSel] = useState<{ n: MapNode; t: Territory } | null>(null);
  const [width, setWidth] = useState(340);

  useFocusEffect(
    useCallback(() => {
      api
        .map()
        .then((m) => (setMap(m), setErr(null)))
        .catch((e) => setErr(errorText(e)));
    }, []),
  );

  const onNode = (t: Territory) => (n: MapNode) => {
    haptic.tap();
    if (n.state === 'available' || n.state === 'completed' || n.state === 'mastered') {
      if (n.kind === 'exam') return setSel({ n, t });
      return openNode(router, n);
    }
    setSel({ n, t });
  };

  return (
    <View style={{ flex: 1 }}>
      <Backdrop glowY={0.0} />
      <SafeAreaView edges={['top']} style={{ flex: 1 }}>
        <View style={styles.top}>
          <Text style={T.title}>Mapa de carrera</Text>
          <Text style={T.small}>Cada distrito es una especialidad. Se abren demostrando dominio ({Math.round((map?.threshold ?? 0.9) * 100)} %).</Text>
        </View>
        <ScrollView contentContainerStyle={styles.scroll} onLayout={(e) => setWidth(e.nativeEvent.layout.width - S.xl * 2)}>
          {err && <Text style={{ color: C.danger }}>{err}</Text>}
          {[...(map?.territories ?? [])].sort((a, b) => Number(b.unlocked) - Number(a.unlocked) || a.stage - b.stage).map((t, ti) => (
            <Animated.View key={t.id} entering={FadeInDown.delay(Math.min(ti, 6) * 60).duration(380)} style={{ marginBottom: S.lg }}>
              <Glass accent={t.unlocked ? t.accent : undefined} style={[!t.unlocked && { opacity: 0.62 }]} testID={`territory-${t.id}`}>
                <View style={styles.tHead}>
                  <View style={[styles.badge, { borderColor: t.accent, backgroundColor: t.accent + '22' }]}>
                    <Text style={{ color: t.accent, fontWeight: '900', fontSize: 15 }}>{t.name.split(' ').map((w) => w[0]).join('').slice(0, 2)}</Text>
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={T.heading}>{t.name}</Text>
                    <Text style={T.label}>{t.tagline}</Text>
                  </View>
                  {!t.unlocked && <Icon name="lock" color={C.mist} />}
                </View>
                {t.unlocked ? (
                  <>
                    <View style={{ marginVertical: S.md, gap: 4 }}>
                      <Progress value={t.nodes.length ? t.progress[0] / t.progress[1] : 0} color={t.accent} height={6} />
                      <Text style={T.label}>
                        {t.progress[0]} de {t.progress[1]} completados
                      </Text>
                    </View>
                    <TerritoryPath t={t} width={Math.max(240, width - S.lg * 2)} onNode={onNode(t)} />
                  </>
                ) : (
                  <Text style={[T.label, { marginTop: S.sm }]}>{t.lock_reason}</Text>
                )}
              </Glass>
            </Animated.View>
          ))}
        </ScrollView>
      </SafeAreaView>

      <Modal visible={!!sel} transparent animationType="fade" onRequestClose={() => setSel(null)}>
        <Pressable style={styles.backdrop} onPress={() => setSel(null)}>
          {sel && (
            <Animated.View entering={FadeIn.duration(200)} style={{ width: '100%' }}>
              <Glass style={{ gap: S.md, backgroundColor: C.panelStrong }}>
                <View style={{ flexDirection: 'row', gap: S.sm }}>
                  <Chip label={stateLabel(sel.n.state).toUpperCase()} color={sel.n.state === 'building' ? C.warning : C.mist} />
                  <Chip label={sel.t.name} color={sel.t.accent} />
                </View>
                <Text style={T.title}>{sel.n.title}</Text>
                {sel.n.state === 'building' ? (
                  <NovaSays
                    expression="explain"
                    text="Este nivel todavía está en construcción en esta versión del juego. Prefiero decírtelo claro antes que darte una pantalla vacía."
                    size={56}
                  />
                ) : sel.n.state === 'locked' ? (
                  <>
                    <NovaSays expression="thinking" text="Aún no. Para abrir este nivel necesitas:" size={56} />
                    {sel.n.requirements.map((r) => (
                      <View key={r} style={{ flexDirection: 'row', gap: S.sm, alignItems: 'center' }}>
                        <Icon name="lock" size={16} color={C.mist} />
                        <Text style={[T.small, { flex: 1 }]}>{r}</Text>
                      </View>
                    ))}
                  </>
                ) : (
                  <NovaSays expression="explain" text="El examen aún no está disponible en esta versión." size={56} />
                )}
                <GlowButton label="Entendido" variant="secondary" onPress={() => setSel(null)} />
              </Glass>
            </Animated.View>
          )}
        </Pressable>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  top: { paddingHorizontal: S.xl, paddingTop: S.md, paddingBottom: S.sm, gap: 4 },
  scroll: { padding: S.xl, paddingBottom: 60 },
  tHead: { flexDirection: 'row', alignItems: 'center', gap: S.md },
  badge: { width: 44, height: 44, borderRadius: 12, borderWidth: 1.5, alignItems: 'center', justifyContent: 'center' },
  node: { width: NODE, height: NODE, borderRadius: NODE / 2, borderWidth: 2.5, alignItems: 'center', justifyContent: 'center' },
  ring: { position: 'absolute', width: NODE, height: NODE, borderRadius: NODE / 2, borderWidth: 2 },
  nodeTitle: { marginTop: 6, fontSize: 13, fontWeight: '700', textAlign: 'center' },
  nodeSub: { fontSize: 11, color: C.mist, textAlign: 'center' },
  backdrop: { flex: 1, backgroundColor: 'rgba(3,6,13,0.75)', justifyContent: 'center', padding: S.xl },
});
