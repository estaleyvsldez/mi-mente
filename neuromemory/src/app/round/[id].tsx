import { useLocalSearchParams } from 'expo-router';
import { ActivityIndicator, View } from 'react-native';
import { CATEGORIES, EXERCISE_TYPES, MODES } from '../../domain/catalog';
import { recommendationText } from '../../domain/difficulty/adaptive';
import { formatDateTime, formatSeconds } from '../../domain/stats/dates';
import { EvaluationCounts, RoundReview } from '../../features/results/RoundReview';
import { Card, EmptyState, Metric, Row, Screen, T } from '../../ui/components/primitives';
import { useTheme } from '../../ui/theme/ThemeContext';
import { SPACE } from '../../ui/theme/tokens';
import { useRepoData } from '../../ui/useRepoData';

const pct = (x: number) => `${Math.round(x * 100)} %`;

/** Revisión detallada de una ronda guardada: qué se presentó, qué respondiste y cada error. */
export default function RoundScreen() {
  const t = useTheme();
  const { id } = useLocalSearchParams<{ id: string }>();
  const { data, loading } = useRepoData((repo) => repo.roundDetail(String(id)), [id]);
  if (loading && !data) {
    return (
      <Screen back title="Ronda">
        <ActivityIndicator color={t.accent} style={{ marginTop: SPACE.xxl }} />
      </Screen>
    );
  }
  if (!data) {
    return (
      <Screen back title="Ronda">
        <EmptyState icon="info" title="Ronda no encontrada" body="Puede que se haya eliminado." />
      </Screen>
    );
  }
  const { record: r, exercise, response, evaluation, decision } = data;
  return (
    <Screen back title={EXERCISE_TYPES[r.typeId].title} subtitle={`${CATEGORIES[r.category].title} · ${MODES[r.mode].title} · ${formatDateTime(r.createdAt)}`}>
      <View style={{ gap: SPACE.lg, marginTop: SPACE.lg }}>
        <Card>
          <Row gap={SPACE.md}>
            <Metric label="Precisión" value={pct(r.accuracy)} />
            <Metric label="Puntos" value={String(r.score)} />
            <Metric label="Nivel" value={String(r.level)} />
          </Row>
          <Row gap={SPACE.md} style={{ marginTop: SPACE.md }}>
            <Metric label="Elementos" value={String(r.itemCount)} />
            <Metric label="Exposición" value={formatSeconds(r.exposureMs)} />
            <Metric label="Respuesta" value={formatSeconds(r.responseTimeMs)} hint={r.timedOut ? 'tiempo agotado' : undefined} />
          </Row>
          {r.secondaryAccuracy !== null ? (
            <T variant="small" tone="muted" style={{ marginTop: SPACE.md }}>
              Tarea secundaria: {pct(r.secondaryAccuracy)} de aciertos.
            </T>
          ) : null}
        </Card>
        {decision ? (
          <Card>
            <T variant="bodyStrong">{recommendationText(decision)}</T>
            {decision.reasons.map((x, i) => (
              <T key={i} variant="small" tone="muted" style={{ marginTop: 4 }}>
                {x}
              </T>
            ))}
          </Card>
        ) : null}
        <Card>
          <EvaluationCounts evaluation={evaluation} />
          <View style={{ height: SPACE.md }} />
          <RoundReview exercise={exercise} response={response} evaluation={evaluation} />
        </Card>
      </View>
    </Screen>
  );
}
