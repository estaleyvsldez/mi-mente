import { StyleSheet, View } from 'react-native';
import Animated, { FadeInDown, ZoomIn } from 'react-native-reanimated';
import { recommendationText } from '../../domain/difficulty/adaptive';
import { formatSeconds } from '../../domain/stats/dates';
import { Icon } from '../../ui/components/Icon';
import { Card, Metric, Pill, Row, T } from '../../ui/components/primitives';
import { ProgressRing, useAnimationsEnabled } from '../../ui/components/Progress';
import { useTheme } from '../../ui/theme/ThemeContext';
import { SPACE } from '../../ui/theme/tokens';
import type { CompletedRound } from '../session/sessionEngine';
import { EvaluationCounts, RoundReview } from './RoundReview';

const pct = (x: number) => `${Math.round(x * 100)} %`;

/** Resultado inmediato de una ronda: precisión, errores visuales y recomendación. */
export function RoundFeedback({ round }: { round: CompletedRound }) {
  const t = useTheme();
  const animations = useAnimationsEnabled();
  const { record, evaluation, decision, comparison, secondary } = round;
  const color = record.accuracy >= 0.85 ? t.success : record.accuracy >= 0.55 ? t.accent : t.danger;
  const enter = (i: number) => (animations ? FadeInDown.delay(i * 70).duration(350) : undefined);
  return (
    <View style={{ gap: SPACE.lg }}>
      <Animated.View entering={animations ? ZoomIn.duration(350) : undefined} style={{ alignItems: 'center', gap: SPACE.sm }}>
        <ProgressRing value={record.accuracy} size={132} stroke={11} color={color}>
          <T variant="hero" style={{ fontSize: 34 }}>
            {pct(record.accuracy)}
          </T>
          <T variant="small" tone="muted">
            precisión
          </T>
        </ProgressRing>
        {comparison.isPersonalBest ? <Pill label="Récord personal en este ejercicio" tone="accent" /> : null}
        {record.timedOut ? <Pill label="Tiempo agotado" tone="danger" /> : null}
      </Animated.View>

      <Animated.View entering={enter(1)}>
        <Card>
          <Row gap={SPACE.md}>
            <Metric label="Puntos" value={String(record.score)} />
            <Metric label="Aciertos" value={`${record.correct}/${record.total}`} />
            <Metric label="Respuesta" value={record.responseTimeMs ? formatSeconds(record.responseTimeMs) : '—'} />
          </Row>
          {secondary ? (
            <T variant="small" tone="muted" style={{ marginTop: SPACE.md }}>
              Tarea secundaria: {secondary.correct} de {secondary.total} correctas{secondary.missed ? ` (${secondary.missed} sin responder)` : ''}.
            </T>
          ) : null}
          {comparison.previousAvgAccuracy !== null ? (
            <Row gap={SPACE.sm} style={{ marginTop: SPACE.md }}>
              <Icon name="stats" size={16} color={t.textMuted} />
              <T variant="small" tone="muted" style={{ flex: 1 }}>
                Media anterior en este ejercicio: {pct(comparison.previousAvgAccuracy)} ({comparison.previousCount} intento
                {comparison.previousCount === 1 ? '' : 's'}).{' '}
                {comparison.deltaAccuracy !== null
                  ? comparison.deltaAccuracy >= 0
                    ? `+${Math.round(comparison.deltaAccuracy * 100)} puntos`
                    : `${Math.round(comparison.deltaAccuracy * 100)} puntos`
                  : ''}
              </T>
            </Row>
          ) : (
            <T variant="small" tone="muted" style={{ marginTop: SPACE.md }}>
              Primer intento en este ejercicio.
            </T>
          )}
        </Card>
      </Animated.View>

      {decision ? (
        <Animated.View entering={enter(2)}>
          <Card accent={decision.action === 'promote' ? t.success : decision.action === 'demote' ? t.warning : undefined}>
            <Row gap={SPACE.sm}>
              <Icon
                name={decision.action === 'promote' ? 'stats' : decision.action === 'demote' ? 'refresh' : 'target'}
                size={18}
                color={decision.action === 'promote' ? t.success : t.accent}
              />
              <T variant="bodyStrong">{recommendationText(decision)}</T>
            </Row>
            {decision.reasons.map((r, i) => (
              <T key={i} variant="small" tone="muted" style={{ marginTop: 4 }}>
                {r}
              </T>
            ))}
            {decision.speedReason ? (
              <T variant="small" tone="ion" style={{ marginTop: 4 }}>
                {decision.speedReason}
              </T>
            ) : null}
          </Card>
        </Animated.View>
      ) : null}

      <Animated.View entering={enter(3)}>
        <Card>
          <T variant="subheading" style={{ marginBottom: SPACE.sm }}>
            Detalle
          </T>
          <EvaluationCounts evaluation={evaluation} />
          <View style={{ height: SPACE.md }} />
          <RoundReview exercise={round.exercise} response={round.response} evaluation={evaluation} />
        </Card>
      </Animated.View>
      <View style={styles.spacer} />
    </View>
  );
}

const styles = StyleSheet.create({ spacer: { height: SPACE.md } });
