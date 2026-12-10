import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';
import { SafeAreaView } from 'react-native-safe-area-context';
import Svg, { Circle } from 'react-native-svg';

import { api, engineName } from '../../api/client';
import type { GameMap, MapNode } from '../../api/types';
import { Backdrop, Particles } from '../../components/Ambient';
import { Icon } from '../../components/Icon';
import { Nova } from '../../components/Nova';
import { Chip, Glass, GlowButton, NovaSays, Progress, SectionTitle } from '../../components/ui';
import { openNode } from '../../state/nav';
import { useSession } from '../../state/session';
import { C, glow, S, T } from '../../theme';

function LevelRing({ level, frac }: { level: number; frac: number }) {
  const r = 26;
  const c = 2 * Math.PI * r;
  return (
    <View style={{ width: 64, height: 64, alignItems: 'center', justifyContent: 'center' }} accessibilityLabel={`Nivel ${level}`}>
      <Svg width={64} height={64} style={StyleSheet.absoluteFill}>
        <Circle cx={32} cy={32} r={r} stroke={C.edge} strokeWidth={5} fill="none" />
        <Circle cx={32} cy={32} r={r} stroke={C.cyan} strokeWidth={5} fill="none" strokeDasharray={`${c * frac} ${c}`} strokeLinecap="round" rotation={-90} origin="32,32" />
      </Svg>
      <Text style={{ color: C.ice, fontWeight: '900', fontSize: 20 }}>{level}</Text>
    </View>
  );
}

export default function HQ() {
  const router = useRouter();
  const { profile, reload } = useSession();
  const [map, setMap] = useState<GameMap | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    await Promise.all([reload(), api.map().then(setMap).catch(() => {})]);
  }, [reload]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  if (!profile) {
    return (
      <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center' }}>
        <Backdrop />
        <Nova size={90} expression="thinking" />
        <Text style={[T.small, { marginTop: S.md }]}>Cargando tu centro de mando…</Text>
      </View>
    );
  }

  const p = profile;
  const frac = p.level_ceil > p.level_floor ? (p.xp - p.level_floor) / (p.level_ceil - p.level_floor) : 1;
  const available: (MapNode & { territory: string; accent: string })[] =
    map?.territories.flatMap((t) => t.nodes.filter((n) => n.state === 'available').map((n) => ({ ...n, territory: t.name, accent: t.accent }))) ?? [];
  const unlocked = p.achievements.filter((a) => a.unlocked_at);
  const greet =
    p.stats.lessons_completed === 0
      ? `Hola, ${p.user.display_name}. Empezamos desde cero: tu primera lección dura unos minutos y no necesitas saber nada.`
      : p.next.node_id
        ? `Buen trabajo, ${p.user.display_name}. ${p.next.why}`
        : `Has completado todo lo disponible por ahora, ${p.user.display_name}. Repite la misión para subir tu dominio.`;

  return (
    <View style={{ flex: 1 }}>
      <Backdrop glowY={0.05} />
      <Particles count={8} />
      <SafeAreaView edges={['top']} style={{ flex: 1 }}>
        <ScrollView
          contentContainerStyle={styles.scroll}
          refreshControl={<RefreshControl refreshing={refreshing} tintColor={C.cyan} onRefresh={async () => (setRefreshing(true), await load(), setRefreshing(false))} />}
        >
          {/* Player header */}
          <Animated.View entering={FadeInDown.duration(380)} style={styles.header}>
            <LevelRing level={p.level} frac={Math.max(0.02, Math.min(1, frac))} />
            <View style={{ flex: 1, gap: 4 }}>
              <Text style={T.label}>{p.user.is_guest ? 'INVITADO' : 'INGENIERO'}</Text>
              <Text style={T.title} numberOfLines={1} testID="player-name">
                {p.user.display_name}
              </Text>
              <Text style={[T.small, { color: C.cyan }]} testID="rank">
                {p.rank.title}
              </Text>
            </View>
          </Animated.View>
          <Animated.View entering={FadeInDown.delay(80).duration(380)} style={{ gap: 6, marginTop: S.md }}>
            <Progress value={frac} />
            <Text style={T.label} testID="xp">
              {p.xp} XP · {Math.max(0, p.level_ceil - p.xp)} XP para el nivel {p.level + 1}
            </Text>
          </Animated.View>

          {/* Continue */}
          <Animated.View entering={FadeInDown.delay(160).duration(420)}>
            <Glass style={[styles.continue, glow(C.cyan, 22, 0.25)]} accent={C.cyan}>
              <NovaSays text={greet} expression={p.next.node_id ? 'happy' : 'celebrate'} size={60} />
              {p.next.node_id && (
                <View style={{ marginTop: S.md, gap: S.sm }}>
                  <View style={{ flexDirection: 'row', gap: S.sm, alignItems: 'center' }}>
                    <Chip label={p.next.kind === 'mission' ? 'MISIÓN' : p.next.kind === 'exam' ? 'EXAMEN' : 'LECCIÓN'} filled />
                    {p.next.company && <Chip label={p.next.company} color={C.violet} />}
                  </View>
                  <Text style={T.heading}>{p.next.title}</Text>
                  <GlowButton label="Continuar" onPress={() => openNode(router, { id: p.next.node_id!, kind: p.next.kind })} icon={<Icon name="play" size={16} color={C.void} />} testID="continue" />
                </View>
              )}
            </Glass>
          </Animated.View>

          {/* Missions available */}
          <SectionTitle right={<Text style={T.label}>{available.length} disponibles</Text>}>Misiones y lecciones</SectionTitle>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: S.md, paddingRight: S.xl }}>
            {available.length === 0 && (
              <Glass style={{ width: 260 }}>
                <Text style={T.small}>Nada pendiente. Repite una misión desde el mapa o explora el laboratorio libre.</Text>
              </Glass>
            )}
            {available.map((n, i) => (
              <Animated.View key={n.id} entering={FadeInDown.delay(200 + i * 70)}>
                <Pressable onPress={() => openNode(router, n)} accessibilityRole="button" accessibilityLabel={`${n.title}, ${n.territory}`} testID={`card-${n.id}`}>
                  <Glass style={styles.card} accent={n.accent}>
                    <Icon name={n.kind === 'mission' ? 'mission' : n.kind === 'exam' ? 'exam' : 'lesson'} color={n.accent} size={26} />
                    <Text style={[T.heading, { marginTop: S.sm }]} numberOfLines={2}>
                      {n.title}
                    </Text>
                    <Text style={T.label}>
                      {n.company ?? n.territory} · {n.minutes} min
                    </Text>
                  </Glass>
                </Pressable>
              </Animated.View>
            ))}
          </ScrollView>

          {/* Quick tiles */}
          <View style={styles.tiles}>
            <Tile icon="map" title="Mapa" sub={`${map?.territories.filter((t) => t.unlocked).length ?? 1} distrito abierto`} onPress={() => router.push('/map')} />
            <Tile icon="lab" title="Laboratorio" sub={`${engineName()} libre`} onPress={() => router.push('/labs')} />
          </View>
          <View style={styles.tiles}>
            <Tile icon="trophy" title="Logros" sub={`${unlocked.length} de ${p.achievements.length}`} onPress={() => router.push('/profile')} />
            <Tile icon="bolt" title="Estadísticas" sub={`${p.stats.queries} consultas · ${p.stats.missions_passed} misiones`} onPress={() => router.push('/profile')} />
          </View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

function Tile({ icon, title, sub, onPress }: { icon: 'map' | 'lab' | 'trophy' | 'bolt'; title: string; sub: string; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} style={{ flex: 1 }} accessibilityRole="button" accessibilityLabel={`${title}: ${sub}`}>
      {({ pressed }) => (
        <Glass style={[styles.tile, pressed && { opacity: 0.75 }]}>
          <Icon name={icon} color={C.cyan} />
          <Text style={[T.heading, { fontSize: 16 }]}>{title}</Text>
          <Text style={T.label} numberOfLines={2}>
            {sub}
          </Text>
        </Glass>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  scroll: { padding: S.xl, paddingBottom: 40 },
  header: { flexDirection: 'row', alignItems: 'center', gap: S.lg },
  continue: { marginTop: S.xl },
  card: { width: 200, minHeight: 140 },
  tiles: { flexDirection: 'row', gap: S.md, marginTop: S.md },
  tile: { gap: 4, minHeight: 104 },
});
