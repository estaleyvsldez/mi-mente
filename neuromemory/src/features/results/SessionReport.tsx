import { router } from 'expo-router';
import { View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';
import type { DecisionSummary, Repository, StoredSession } from '../../data/repository';
import { CATEGORIES, EXERCISE_TYPES, MODES } from '../../domain/catalog';
import { recommendationText } from '../../domain/difficulty/adaptive';
import { formatDateTime, formatDuration, formatSeconds } from '../../domain/stats/dates';
import type { RoundRecord } from '../../domain/stats/records';
import { LineChart } from '../../ui/charts/Charts';
import { CategoryGlyph } from '../../ui/components/CategoryGlyph';
import { Icon } from '../../ui/components/Icon';
import { Card, Divider, EmptyState, ListRow, Metric, Pill, Row, Section, T } from '../../ui/components/primitives';
import { ProgressRing, useAnimationsEnabled } from '../../ui/components/Progress';
import { useTheme } from '../../ui/theme/ThemeContext';
import { SPACE } from '../../ui/theme/tokens';
import { useRepoData } from '../../ui/useRepoData';
import { achievementById } from '../session/sessionEngine';

const pct = (x: number) => `${Math.round(x * 100)} %`;

export interface SessionReportData {
  session: StoredSession;
  rounds: RoundRecord[];
  previous: StoredSession[];
  lastDecision: DecisionSummary | null;
}

/** Carga una sesión con sus rondas y las sesiones anteriores comparables (mismo modo y categoría). */
export async function loadSessionReport(repo: Repository, id: string): Promise<SessionReportData | null> {
  const session = await repo.getSession(id);
  if (!session) return null;
  const [rounds, sameMode] = await Promise.all([repo.roundsOfSession(id), repo.listSessions({ mode: session.mode, limit: 200 })]);
  const previous = sameMode.filter(
    (s) => s.id !== id && s.status === 'completed' && s.startedAt < session.startedAt && s.category === session.category && s.roundsCompleted > 0,
  );
  const adaptiveRounds = rounds.filter((r) => r.adaptive);
  const last = adaptiveRounds[adaptiveRounds.length - 1];
  const lastDecision = last ? ((await repo.roundDetail(last.id))?.decision ?? null) : null;
  return { session, rounds, previous, lastDecision };
}

export function useSessionReport(id: string | null) {
  return useRepoData((repo) => (id ? loadSessionReport(repo, id) : Promise.resolve(null)), [id]);
}

/** Informe completo de una sesión: usado al terminar y desde el historial. */
export function SessionReport({ data }: { data: SessionReportData }) {
  const t = useTheme();
  const animations = useAnimationsEnabled();
  const { session, rounds, previous, lastDecision } = data;
  const enter = (i: number) => (animations ? FadeInDown.delay(i * 70).duration(380) : undefined);

  if (rounds.length === 0) {
    return <EmptyState icon="info" title="Sin rondas" body="Esta sesión no tiene rondas guardadas." />;
  }

  const correct = rounds.reduce((a, r) => a + r.correct, 0);
  const total = rounds.reduce((a, r) => a + r.total, 0);
  const errors = rounds.reduce((a, r) => a + r.errors, 0);
  const respItems = rounds.reduce((a, r) => a + r.itemCount, 0);
  const msPerItem = respItems ? rounds.reduce((a, r) => a + r.responseTimeMs, 0) / respItems : 0;
  const prevAvg = previous.length ? previous.reduce((a, s) => a + s.accuracy, 0) / previous.length : null;
  const prevBest = previous.reduce((m, s) => Math.max(m, s.score), 0);
  const isRecord = previous.length > 0 && session.score > prevBest;
  const summary = session.summary ?? {};
  const categories = Array.from(new Set(rounds.map((r) => r.category)));
  const color = session.accuracy >= 0.85 ? t.success : session.accuracy >= 0.55 ? t.accent : t.danger;

  return (
    <View style={{ gap: SPACE.lg }}>
      <Animated.View entering={enter(0)}>
        <Card>
          <Row gap={SPACE.lg}>
            <ProgressRing value={session.accuracy} size={104} stroke={10} color={color}>
              <T variant="heading">{pct(session.accuracy)}</T>
              <T variant="small" tone="muted" style={{ marginTop: -2 }}>
                precisión
              </T>
            </ProgressRing>
            <View style={{ flex: 1, gap: 4 }}>
              <T variant="caption" tone="muted">
                Puntuación
              </T>
              <T variant="hero" style={{ fontSize: 40, lineHeight: 46 }}>
                {session.score}
              </T>
              <Row gap={SPACE.xs} style={{ flexWrap: 'wrap' }}>
                {isRecord ? <Pill label="Récord personal" tone="accent" /> : null}
                {session.status === 'abandoned' ? <Pill label="Incompleta" tone="danger" /> : null}
                {summary.levelReached ? <Pill label={`Nivel ${summary.levelReached}`} tone="ion" /> : null}
              </Row>
            </View>
          </Row>
          <Divider />
          <Row gap={SPACE.md}>
            <Metric label="Aciertos" value={`${correct}/${total}`} />
            <Metric label="Errores" value={String(errors)} tone={errors ? 'danger' : 'default'} />
            <Metric label="Tiempo" value={formatDuration(session.durationMs)} />
          </Row>
          <Row gap={SPACE.md} style={{ marginTop: SPACE.md }}>
            <Metric label="Rondas" value={String(rounds.length)} />
            <Metric label="Respuesta" value={`${formatSeconds(msPerItem)}`} hint="por elemento" />
            <Metric label="Mejor ronda" value={String(Math.max(...rounds.map((r) => r.score)))} />
          </Row>
        </Card>
      </Animated.View>

      {summary.assessmentIndex !== undefined ? (
        <Animated.View entering={enter(1)}>
          <Card accent={t.ion}>
            <T variant="subheading">Índice de evaluación: {summary.assessmentIndex}</T>
            <T variant="small" tone="muted" style={{ marginTop: 4 }}>
              Media de precisión en la batería estándar de 8 pruebas, siempre con los mismos parámetros. Sirve para comparar tus propios resultados a lo largo
              del tiempo; no es una medida clínica.
            </T>
          </Card>
        </Animated.View>
      ) : null}

      {summary.enduranceTrend ? (
        <Animated.View entering={enter(1)}>
          <Card accent={summary.enduranceTrend.delta < -0.05 ? t.warning : t.success}>
            <T variant="subheading">
              {summary.enduranceTrend.delta < -0.05 ? 'Tu precisión bajó en la segunda mitad' : 'Mantuviste la precisión hasta el final'}
            </T>
            <T variant="small" tone="muted" style={{ marginTop: 4 }}>
              Primera mitad {pct(summary.enduranceTrend.firstHalf)} · segunda mitad {pct(summary.enduranceTrend.secondHalf)}
            </T>
          </Card>
        </Animated.View>
      ) : null}

      <Animated.View entering={enter(2)}>
        <Card>
          <Row gap={SPACE.sm}>
            <Icon name="stats" size={18} color={t.textMuted} />
            <T variant="subheading">Comparación</T>
          </Row>
          {prevAvg === null ? (
            <T tone="muted" style={{ marginTop: SPACE.sm }}>
              Es tu primera sesión de {MODES[session.mode].title.toLowerCase()}
              {session.category ? ` en ${CATEGORIES[session.category].title.toLowerCase()}` : ''}. Las próximas se compararán con esta.
            </T>
          ) : (
            <View style={{ marginTop: SPACE.sm, gap: 4 }}>
              <T>
                Precisión {pct(session.accuracy)} frente a una media de {pct(prevAvg)} en {previous.length} sesión{previous.length === 1 ? '' : 'es'} anterior
                {previous.length === 1 ? '' : 'es'} ({session.accuracy - prevAvg >= 0 ? '+' : ''}
                {Math.round((session.accuracy - prevAvg) * 100)} puntos).
              </T>
              <T tone="muted" variant="small">
                Mejor puntuación anterior: {prevBest}.
              </T>
            </View>
          )}
        </Card>
      </Animated.View>

      {lastDecision ? (
        <Animated.View entering={enter(3)}>
          <Card accent={lastDecision.action === 'promote' ? t.success : lastDecision.action === 'demote' ? t.warning : t.accent}>
            <T variant="caption" tone="muted">
              Recomendación para el próximo ejercicio
            </T>
            <T variant="subheading" style={{ marginTop: 4 }}>
              {recommendationText(lastDecision)}
            </T>
            {lastDecision.reasons.slice(0, 2).map((r, i) => (
              <T key={i} variant="small" tone="muted" style={{ marginTop: 4 }}>
                {r}
              </T>
            ))}
          </Card>
        </Animated.View>
      ) : null}

      {summary.unlockedAchievements?.length ? (
        <Animated.View entering={enter(4)}>
          <Section title="Logros desbloqueados">
            {summary.unlockedAchievements.map((id) => {
              const a = achievementById(id);
              if (!a) return null;
              return (
                <Card key={id} style={{ marginBottom: SPACE.sm }}>
                  <Row gap={SPACE.md}>
                    <Icon name="trophy" color={t.accent} />
                    <View style={{ flex: 1 }}>
                      <T variant="bodyStrong">{a.title}</T>
                      <T variant="small" tone="muted">
                        {a.description}
                      </T>
                    </View>
                  </Row>
                </Card>
              );
            })}
          </Section>
        </Animated.View>
      ) : null}

      {rounds.length >= 3 ? (
        <Card>
          <LineChart
            title="Precisión por ronda"
            data={rounds.map((r) => ({ label: String(r.index + 1), value: r.accuracy, detail: EXERCISE_TYPES[r.typeId].title }))}
            max={1}
            format={(v) => pct(v)}
          />
        </Card>
      ) : null}

      <Section title="Rondas">
        <Card style={{ paddingVertical: SPACE.xs }}>
          {rounds.map((r, i) => (
            <View key={r.id}>
              {i > 0 ? <Divider /> : null}
              <ListRow
                title={`${r.index + 1}. ${EXERCISE_TYPES[r.typeId].title}`}
                subtitle={`${pct(r.accuracy)} · ${r.correct}/${r.total} · nivel ${r.level} · ${r.itemCount} elementos · ${formatSeconds(r.exposureMs)}`}
                left={<CategoryGlyph category={r.category} size={34} />}
                onPress={() => router.push({ pathname: '/round/[id]', params: { id: r.id } })}
              />
            </View>
          ))}
        </Card>
      </Section>

      <T variant="small" tone="faint" style={{ textAlign: 'center' }}>
        {MODES[session.mode].title}
        {categories.length === 1 ? ` · ${CATEGORIES[categories[0]].title}` : ''} · {formatDateTime(session.startedAt)}
      </T>
    </View>
  );
}
