import { router } from 'expo-router';
import { View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';
import { CATEGORIES, EXERCISE_TYPES, MODES } from '../../domain/catalog';
import { CATEGORY_IDS, type CategoryId } from '../../domain/core/types';
import { dailyGoalProgress, weeklyChallenges } from '../../domain/motivation/goals';
import { dailyPlan } from '../../domain/modes/planner';
import { computeStreak } from '../../domain/stats/aggregate';
import { dayKey } from '../../domain/stats/dates';
import { baseConfig, launchSession, resumeStoredSession } from '../../features/session/launch';
import { useAppStore } from '../../store/appStore';
import { CategoryGlyph } from '../../ui/components/CategoryGlyph';
import { Icon } from '../../ui/components/Icon';
import { Button, Card, IconButton, Metric, Pill, Row, Screen, Section, T } from '../../ui/components/primitives';
import { ProgressBar, ProgressRing, useAnimationsEnabled } from '../../ui/components/Progress';
import { useTheme } from '../../ui/theme/ThemeContext';
import { RADIUS, SPACE } from '../../ui/theme/tokens';
import { useRepoData } from '../../ui/useRepoData';

function greeting(name: string): string {
  const h = new Date().getHours();
  const base = h < 6 ? 'Buenas noches' : h < 14 ? 'Buenos días' : h < 21 ? 'Buenas tardes' : 'Buenas noches';
  return name ? `${base}, ${name}` : base;
}

/** Categoría recomendada: la menos practicada en los últimos 7 días (desempate: menor precisión). */
function recommendCategory(
  rounds: Array<{ category: CategoryId; createdAt: number; accuracy: number }>,
  now: number,
): { category: CategoryId; reason: string } {
  const week = rounds.filter((r) => r.createdAt >= now - 7 * 86400000);
  const scored = CATEGORY_IDS.map((c) => {
    const rs = week.filter((r) => r.category === c);
    const acc = rs.length ? rs.reduce((a, r) => a + r.accuracy, 0) / rs.length : 0;
    return { c, n: rs.length, acc };
  }).sort((a, b) => a.n - b.n || a.acc - b.acc);
  const best = scored[0];
  return {
    category: best.c,
    reason: best.n === 0 ? 'No la has entrenado en los últimos 7 días.' : `Es la que menos has practicado esta semana (${best.n} rondas).`,
  };
}

export default function Home() {
  const t = useTheme();
  const animations = useAnimationsEnabled();
  const settings = useAppStore((s) => s.settings);
  const progress = useAppStore((s) => s.progress);
  const { data } = useRepoData(async (repo) => {
    const [rounds, active, daily] = await Promise.all([repo.allRounds(), repo.getActiveSession(), repo.dailyHistory()]);
    return { rounds, active, daily, now: Date.now() };
  });
  if (!data) return <Screen tabBarSpace>{null}</Screen>;
  const now = data.now;
  const rounds = data?.rounds ?? [];
  const goal = dailyGoalProgress(rounds, { rounds: settings.dailyGoalRounds, minutes: settings.dailyGoalMinutes }, now);
  const streak = computeStreak(
    rounds.map((r) => r.createdAt),
    now,
  );
  const weekly = weeklyChallenges(rounds, now);
  const today = dayKey(now);
  const plan = dailyPlan(today);
  const dailyDone = data?.daily.some((d) => d.dateKey === today) ?? false;
  const rec = recommendCategory(rounds, now);
  const enter = (i: number) => (animations ? FadeInDown.delay(i * 60).duration(380) : undefined);
  const goalFraction = Math.min(1, goal.doneRounds / Math.max(1, goal.targetRounds));

  return (
    <Screen tabBarSpace right={<IconButton icon="settings" label="Ajustes" onPress={() => router.push('/settings')} />}>
      <Animated.View entering={enter(0)}>
        <T variant="caption" tone="muted">
          {new Date(now).toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric', month: 'long' })}
        </T>
        <T variant="title" accessibilityRole="header" style={{ marginTop: 4 }}>
          {greeting(settings.displayName)}
        </T>
      </Animated.View>

      {data?.active ? (
        <Animated.View entering={enter(1)} style={{ marginTop: SPACE.lg }}>
          <Card accent={t.ion}>
            <Row gap={SPACE.md}>
              <Icon name="refresh" color={t.ion} />
              <View style={{ flex: 1 }}>
                <T variant="bodyStrong">Tienes una sesión sin terminar</T>
                <T variant="small" tone="muted">
                  {MODES[data.active.mode].title} · {data.active.roundsCompleted} ronda{data.active.roundsCompleted === 1 ? '' : 's'} guardada
                  {data.active.roundsCompleted === 1 ? '' : 's'}
                </T>
              </View>
            </Row>
            <Row gap={SPACE.sm} style={{ marginTop: SPACE.md }}>
              <Button
                label="Descartar"
                variant="ghost"
                size="md"
                style={{ flex: 1 }}
                onPress={async () => {
                  await useAppStore.getState().repo?.discardSession(data.active!.id);
                  useAppStore.getState().bumpData();
                }}
              />
              <Button label="Continuar" size="md" style={{ flex: 1 }} onPress={() => resumeStoredSession(data.active!)} />
            </Row>
          </Card>
        </Animated.View>
      ) : null}

      <Animated.View entering={enter(2)} style={{ marginTop: SPACE.lg }}>
        <Card>
          <Row gap={SPACE.lg}>
            <ProgressRing value={goalFraction} size={84} stroke={9}>
              <T variant="heading">{goal.doneRounds}</T>
              <T variant="small" tone="muted" style={{ marginTop: -4 }}>
                de {goal.targetRounds}
              </T>
            </ProgressRing>
            <View style={{ flex: 1, gap: 4 }}>
              <T variant="subheading">{goal.completed ? 'Objetivo diario cumplido' : 'Objetivo diario'}</T>
              <T variant="small" tone="muted">
                {goal.doneRounds} de {goal.targetRounds} rondas · {goal.doneMinutes} de {goal.targetMinutes} min
              </T>
              <Row gap={SPACE.sm} style={{ marginTop: 6 }}>
                <Icon name="flame" size={18} color={streak.current > 0 ? t.accent : t.textFaint} />
                <T variant="bodyStrong">
                  {streak.current} día{streak.current === 1 ? '' : 's'} de racha
                </T>
              </Row>
              {!streak.trainedToday && streak.current > 0 ? (
                <T variant="small" tone="accent">
                  Entrena hoy para mantenerla.
                </T>
              ) : null}
            </View>
          </Row>
        </Card>
      </Animated.View>

      <Animated.View entering={enter(3)}>
        <Section title="Desafío diario" action={dailyDone ? <Pill label="Completado" tone="success" /> : <Pill label="5 ejercicios" tone="accent" />}>
          <Card onPress={() => launchSession(baseConfig('daily'))} accessibilityLabel="Empezar el desafío diario">
            <Row gap={SPACE.sm} style={{ flexWrap: 'wrap' }}>
              {plan.map((p, i) => (
                <View
                  key={i}
                  style={{
                    flexDirection: 'row',
                    alignItems: 'center',
                    gap: 6,
                    paddingVertical: 6,
                    paddingHorizontal: 10,
                    borderRadius: RADIUS.pill,
                    backgroundColor: t.surfaceAlt,
                  }}
                >
                  <CategoryGlyph category={p.category} size={16} />
                  <T variant="small">{EXERCISE_TYPES[p.typeId].title}</T>
                </View>
              ))}
            </Row>
            <Row style={{ marginTop: SPACE.md, justifyContent: 'space-between' }}>
              <T variant="small" tone="muted">
                {dailyDone ? 'Puedes repetirlo para mejorar tu resultado.' : 'Nuevos ejercicios cada día, a tu nivel.'}
              </T>
              <Icon name="chevron" size={18} color={t.textFaint} />
            </Row>
          </Card>
        </Section>
      </Animated.View>

      <Animated.View entering={enter(4)}>
        <Section title="Recomendado">
          <Card onPress={() => launchSession(baseConfig('free', rec.category))} accessibilityLabel={`Entrenar ${CATEGORIES[rec.category].title}`}>
            <Row gap={SPACE.md}>
              <View style={{ width: 48, height: 48, borderRadius: RADIUS.md, backgroundColor: t.surfaceAlt, alignItems: 'center', justifyContent: 'center' }}>
                <CategoryGlyph category={rec.category} size={28} />
              </View>
              <View style={{ flex: 1 }}>
                <T variant="subheading">{CATEGORIES[rec.category].title}</T>
                <T variant="small" tone="muted">
                  {rec.reason} Nivel {progress[rec.category]?.level ?? 1}.
                </T>
              </View>
              <Icon name="play" size={18} color={t.accent} />
            </Row>
          </Card>
        </Section>
      </Animated.View>

      <Animated.View entering={enter(5)}>
        <Section title="Desafíos de la semana">
          <Card>
            <View style={{ gap: SPACE.lg }}>
              {weekly.challenges.map((c) => (
                <View key={c.id} accessible accessibilityLabel={`${c.title}: ${c.description} ${c.current} de ${c.target}${c.completed ? ', completado' : ''}`}>
                  <Row style={{ justifyContent: 'space-between' }}>
                    <T variant="bodyStrong">{c.title}</T>
                    {c.completed ? (
                      <Icon name="check" size={18} color={t.success} strokeWidth={2.4} />
                    ) : (
                      <T variant="small" tone="muted">{`${c.current}/${c.target}`}</T>
                    )}
                  </Row>
                  <T variant="small" tone="muted" style={{ marginBottom: 6 }}>
                    {c.description}
                  </T>
                  <ProgressBar value={c.current / c.target} color={c.completed ? t.success : t.accent} />
                </View>
              ))}
            </View>
          </Card>
        </Section>
      </Animated.View>

      <Animated.View entering={enter(6)}>
        <Section
          title="Nivel por categoría"
          action={
            <T variant="small" tone="accent" onPress={() => router.push('/stats')}>
              Ver progreso
            </T>
          }
        >
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: SPACE.sm }}>
            {CATEGORY_IDS.map((c) => (
              <Card
                key={c}
                onPress={() => router.push({ pathname: '/configure', params: { mode: 'free', category: c } })}
                style={{ width: '48.5%', padding: SPACE.md }}
                accessibilityLabel={`${CATEGORIES[c].title}, nivel ${progress[c]?.level ?? 1}`}
              >
                <Row gap={SPACE.sm}>
                  <CategoryGlyph category={c} size={22} />
                  <T variant="small" numberOfLines={1} style={{ flex: 1 }}>
                    {CATEGORIES[c].title}
                  </T>
                </Row>
                <Row style={{ marginTop: SPACE.sm, alignItems: 'flex-end', gap: 4 }}>
                  <T variant="caption" tone="muted" style={{ marginBottom: 4 }}>
                    Nivel
                  </T>
                  <T variant="metric">{progress[c]?.level ?? 1}</T>
                </Row>
              </Card>
            ))}
          </View>
        </Section>
      </Animated.View>

      <View style={{ marginTop: SPACE.xl }}>
        <Row gap={SPACE.md}>
          <Metric label="Rondas hoy" value={String(goal.doneRounds)} />
          <Metric label="Mejor racha" value={`${streak.longest} d`} />
          <Metric label="Total rondas" value={String(rounds.length)} />
        </Row>
      </View>
    </Screen>
  );
}
