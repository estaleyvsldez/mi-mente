import { Redirect, router } from 'expo-router';
import { useCallback, useState } from 'react';
import { Alert, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { plannedRoundCount } from '../domain/modes/planner';
import { ExerciseRunner } from '../features/exercise/ExerciseRunner';
import { RoundFeedback } from '../features/results/RoundFeedback';
import type { CompletedRound, RoundInput } from '../features/session/sessionEngine';
import { useSessionStore } from '../store/sessionStore';
import { Button, Row, T } from '../ui/components/primitives';
import { haptic, playSound } from '../ui/feedback';
import { useTheme } from '../ui/theme/ThemeContext';
import { SPACE } from '../ui/theme/tokens';

export default function SessionScreen() {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  const runtime = useSessionStore((s) => s.runtime);
  const busy = useSessionStore((s) => s.busy);
  const error = useSessionStore((s) => s.error);
  const submit = useSessionStore((s) => s.submit);
  const finish = useSessionStore((s) => s.finish);
  const [feedback, setFeedback] = useState<CompletedRound | null>(null);

  const onSubmit = useCallback(
    async (input: Omit<RoundInput, 'now'>) => {
      const done = await submit(input);
      if (done) {
        const good = done.record.accuracy >= 0.8;
        playSound(good ? 'correct' : 'wrong');
        haptic(good ? 'success' : 'error');
        setFeedback(done);
      }
    },
    [submit],
  );

  const goToResults = useCallback(async () => {
    const hadRounds = (useSessionStore.getState().runtime?.records.length ?? 0) > 0;
    await finish();
    const state = useSessionStore.getState();
    if (state.error) return;
    if (hadRounds) {
      playSound('complete');
      router.replace('/results');
    } else {
      state.clear();
      router.replace('/home');
    }
  }, [finish]);

  if (!runtime) return <Redirect href="/home" />;

  const done = runtime.records.length;
  const total = plannedRoundCount(runtime.config);
  const progressText = total ? `Ronda ${Math.min(done + 1, total)} de ${total}` : `Ronda ${done + 1}`;

  const onExit = () => {
    Alert.alert(
      '¿Salir del entrenamiento?',
      done ? `Llevas ${done} ronda${done === 1 ? '' : 's'} guardada${done === 1 ? '' : 's'}.` : 'Aún no has completado ninguna ronda.',
      [
        { text: 'Seguir entrenando', style: 'cancel' },
        ...(done
          ? [
              {
                text: 'Pausar (continuar más tarde)',
                onPress: () => {
                  useSessionStore.getState().clear();
                  router.replace('/home');
                },
              },
            ]
          : []),
        { text: done ? 'Terminar y ver resultados' : 'Salir', style: 'destructive' as const, onPress: goToResults },
      ],
    );
  };

  if (feedback) {
    const hasNext = !!runtime.current;
    return (
      <View style={{ flex: 1, backgroundColor: t.bg }}>
        <ScrollView contentContainerStyle={{ paddingTop: insets.top + SPACE.lg, paddingHorizontal: SPACE.lg, paddingBottom: SPACE.xl }}>
          <T variant="caption" tone="muted" style={{ textAlign: 'center' }}>
            {feedback.exercise.title} · ronda {feedback.record.index + 1}
          </T>
          <View style={{ height: SPACE.lg }} />
          <RoundFeedback round={feedback} />
        </ScrollView>
        <View style={[styles.footer, { borderTopColor: t.border, paddingBottom: insets.bottom + SPACE.md }]}>
          <Row gap={SPACE.sm}>
            {hasNext ? <Button label="Terminar" variant="ghost" onPress={goToResults} style={{ flex: 1 }} /> : null}
            <Button
              label={hasNext ? 'Siguiente ronda' : 'Ver resultados'}
              icon={hasNext ? 'play' : 'stats'}
              loading={busy}
              onPress={() => (hasNext ? setFeedback(null) : goToResults())}
              style={{ flex: 2 }}
            />
          </Row>
        </View>
      </View>
    );
  }

  if (!runtime.current || !runtime.exercise) {
    // Sesión agotada (p. ej. contrarreloj sin tiempo) sin feedback pendiente.
    return (
      <View style={{ flex: 1, backgroundColor: t.bg, justifyContent: 'center', padding: SPACE.xl, gap: SPACE.lg }}>
        <T variant="title">Sesión terminada</T>
        <Button label="Ver resultados" onPress={goToResults} loading={busy} />
      </View>
    );
  }

  return (
    <View style={{ flex: 1 }}>
      <ExerciseRunner
        key={`${runtime.sessionId}-${done}`}
        exercise={runtime.exercise}
        label={runtime.current.label}
        progressText={progressText}
        busy={busy}
        onSubmit={onSubmit}
        onExit={onExit}
      />
      {error ? (
        <View style={[styles.error, { backgroundColor: t.dangerSoft, bottom: insets.bottom + 90 }]}>
          <T variant="small" tone="danger">
            No se pudo guardar la ronda: {error}
          </T>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  footer: { paddingHorizontal: SPACE.lg, paddingTop: SPACE.md, borderTopWidth: StyleSheet.hairlineWidth },
  error: { position: 'absolute', left: SPACE.lg, right: SPACE.lg, padding: SPACE.md, borderRadius: 12 },
});
