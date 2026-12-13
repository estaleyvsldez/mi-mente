import { router } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, View } from 'react-native';
import { CATEGORIES } from '../../domain/catalog';
import { MAX_LEVEL } from '../../domain/difficulty/levels';
import { dailySeries, monthlySeries, overview, weeklySeries, type Bucket } from '../../domain/stats/aggregate';
import { formatDateTime, formatDuration, formatSeconds, shortDate, shortMonth } from '../../domain/stats/dates';
import { useAppStore } from '../../store/appStore';
import { BarChart, LabeledBars, LineChart, type Point } from '../../ui/charts/Charts';
import { CategoryGlyph } from '../../ui/components/CategoryGlyph';
import { Button, Card, EmptyState, Metric, Row, Screen, Section, Segmented, T } from '../../ui/components/primitives';
import { ProgressBar } from '../../ui/components/Progress';
import { useTheme } from '../../ui/theme/ThemeContext';
import { SPACE } from '../../ui/theme/tokens';
import { useRepoData } from '../../ui/useRepoData';

type Range = 'days' | 'weeks' | 'months';
const pct = (x: number) => `${Math.round(x * 100)} %`;

export default function Stats() {
  const t = useTheme();
  const progress = useAppStore((s) => s.progress);
  const [range, setRange] = useState<Range>('weeks');
  const { data, loading } = useRepoData(async (repo) => {
    const [rounds, sessions] = await Promise.all([repo.allRounds(), repo.allSessions()]);
    return { rounds, sessions, now: Date.now() };
  });

  if (!data) {
    return (
      <Screen title="Estadísticas" tabBarSpace>
        {loading ? <ActivityIndicator color={t.accent} style={{ marginTop: SPACE.xxl }} /> : null}
      </Screen>
    );
  }
  const { rounds, sessions, now } = data;
  if (rounds.length === 0) {
    return (
      <Screen title="Estadísticas" tabBarSpace>
        <EmptyState
          icon="stats"
          title="Todavía no hay datos"
          body="Las estadísticas se calculan solo con tus rondas reales. Completa tu primera sesión para verlas."
          action={<Button label="Entrenar" icon="play" onPress={() => router.push('/train')} />}
        />
      </Screen>
    );
  }

  const ov = overview(rounds, sessions, progress, now);
  const buckets: Bucket[] =
    range === 'days' ? dailySeries(rounds, 14, now) : range === 'weeks' ? weeklySeries(rounds, 12, now) : monthlySeries(rounds, 12, now);
  const label = (b: Bucket) => (range === 'months' ? shortMonth(b.start) : shortDate(b.start));
  const series = (f: (b: Bucket) => number | null): Point[] =>
    buckets.map((b) => ({
      label: label(b),
      value: f(b),
      detail: `${b.rounds} ronda${b.rounds === 1 ? '' : 's'}`,
    }));
  const assessments = sessions
    .filter((s) => s.mode === 'assessment' && s.status === 'completed' && s.summary?.assessmentIndex !== undefined)
    .sort((a, b) => a.startedAt - b.startedAt)
    .slice(-12);
  const trained = ov.categories.filter((c) => c.rounds > 0);

  return (
    <Screen title="Estadísticas" subtitle="Calculadas a partir de tus rondas guardadas." tabBarSpace>
      <Card style={{ marginTop: SPACE.lg }}>
        <Row gap={SPACE.md}>
          <Metric label="Precisión" value={ov.accuracy === null ? '—' : pct(ov.accuracy)} hint={`${ov.totalRounds} ronda${ov.totalRounds === 1 ? '' : 's'}`} />
          <Metric label="Racha" value={`${ov.streak.current} d`} hint={`mejor: ${ov.streak.longest} d`} tone={ov.streak.current ? 'accent' : 'default'} />
          <Metric label="Entrenado" value={formatDuration(ov.totalDurationMs)} hint={`${ov.totalSessions} sesi${ov.totalSessions === 1 ? 'ón' : 'ones'}`} />
        </Row>
        <Row gap={SPACE.md} style={{ marginTop: SPACE.lg }}>
          <Metric label="Mejor ronda" value={String(ov.bestRoundScore)} hint="puntos" />
          <Metric label="Mejor sesión" value={String(ov.bestSessionScore)} hint="puntos" />
          <Metric label="Nivel máx." value={String(ov.maxLevel)} hint={`de ${MAX_LEVEL}`} />
        </Row>
        <Row gap={SPACE.md} style={{ marginTop: SPACE.lg }}>
          <Metric label="Respuesta media" value={ov.avgResponseMsPerItem === null ? '—' : formatSeconds(ov.avgResponseMsPerItem)} hint="por elemento" />
        </Row>
      </Card>

      <Section title="Evolución">
        <Segmented
          label="Periodo"
          value={range}
          onChange={setRange}
          options={[
            { value: 'days', label: '14 días' },
            { value: 'weeks', label: '12 semanas' },
            { value: 'months', label: '12 meses' },
          ]}
        />
        <Card style={{ marginTop: SPACE.md }}>
          <LineChart title="Precisión media" data={series((b) => b.accuracy)} max={1} format={pct} color={t.accent} />
        </Card>
        <Card style={{ marginTop: SPACE.md }}>
          <BarChart
            title="Minutos entrenados"
            data={series((b) => (b.rounds ? b.durationMs / 60000 : 0))}
            format={(v) => `${v.toLocaleString('es-ES', { maximumFractionDigits: 1 })} min`}
            color={t.ion}
          />
        </Card>
        <Card style={{ marginTop: SPACE.md }}>
          <LineChart title="Tiempo de respuesta por elemento" data={series((b) => b.msPerItem)} format={(v) => formatSeconds(v)} color={t.textMuted} />
          <T variant="small" tone="faint" style={{ marginTop: SPACE.xs }}>
            Más bajo es más rápido. La velocidad se analiza por separado de la precisión.
          </T>
        </Card>
      </Section>

      <Section title="Rendimiento por categoría">
        <Card>
          <LabeledBars
            rows={ov.categories.map((c) => ({
              label: CATEGORIES[c.category].title,
              value: c.accuracy,
              color: t.categories[c.category],
              detail: c.rounds ? `${c.rounds} rondas` : 'sin datos',
            }))}
            format={pct}
          />
        </Card>
      </Section>

      <Section title="Niveles">
        <Card style={{ gap: SPACE.md }}>
          {ov.categories.map((c) => {
            const p = progress[c.category];
            return (
              <View key={c.category} accessible accessibilityLabel={`${CATEGORIES[c.category].title}: nivel actual ${c.currentLevel}, máximo ${c.maxLevel}`}>
                <Row gap={SPACE.sm}>
                  <CategoryGlyph category={c.category} size={20} />
                  <T variant="bodyStrong" style={{ flex: 1 }}>
                    {CATEGORIES[c.category].title}
                  </T>
                  <T variant="small" tone="muted">
                    nivel {c.currentLevel} · máx. {c.maxLevel || '—'}
                    {p && p.speedFactor !== 1 ? ` · velocidad ×${(1 / p.speedFactor).toLocaleString('es-ES', { maximumFractionDigits: 2 })}` : ''}
                  </T>
                </Row>
                <View style={{ marginTop: 6 }}>
                  <ProgressBar value={c.currentLevel / MAX_LEVEL} color={t.categories[c.category]} />
                </View>
              </View>
            );
          })}
        </Card>
      </Section>

      {trained.length ? (
        <Section title="Velocidad de respuesta por categoría">
          <Card>
            <LabeledBars
              rows={trained.map((c) => ({
                label: CATEGORIES[c.category].title,
                value: c.avgResponseMsPerItem === null ? null : c.avgResponseMsPerItem / 1000,
                color: t.categories[c.category],
                detail: c.trend === null ? undefined : `tendencia ${c.trend >= 0 ? '+' : ''}${Math.round(c.trend * 100)} pts`,
              }))}
              max={Math.max(1, ...trained.map((c) => (c.avgResponseMsPerItem ?? 0) / 1000))}
              format={(v) => `${v.toLocaleString('es-ES', { maximumFractionDigits: 1 })} s`}
            />
            <T variant="small" tone="faint" style={{ marginTop: SPACE.sm }}>
              Segundos por elemento al responder. La tendencia compara la precisión de tus últimas 5 rondas con las 5 anteriores.
            </T>
          </Card>
        </Section>
      ) : null}

      <Section title="Evaluaciones">
        <Card>
          {assessments.length >= 2 ? (
            <LineChart
              title="Índice de evaluación"
              data={assessments.map((s) => ({
                label: shortDate(s.startedAt),
                value: s.summary!.assessmentIndex!,
                detail: formatDateTime(s.startedAt),
              }))}
              max={100}
              format={(v) => String(Math.round(v))}
              color={t.ion}
            />
          ) : (
            <T tone="muted">
              {assessments.length === 1
                ? `Índice de tu única evaluación: ${assessments[0].summary!.assessmentIndex}. Haz otra para ver la evolución.`
                : 'Completa el modo Evaluación para obtener un índice comparable a lo largo del tiempo.'}
            </T>
          )}
        </Card>
      </Section>

      <T variant="small" tone="faint" style={{ marginTop: SPACE.xl, textAlign: 'center' }}>
        Estas puntuaciones reflejan tu rendimiento en los ejercicios de NeuroMemory. No son una medida clínica de inteligencia ni de capacidad cerebral.
      </T>
    </Screen>
  );
}
