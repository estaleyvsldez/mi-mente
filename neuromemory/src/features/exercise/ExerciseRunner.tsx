import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import Animated, { FadeIn, FadeOut, ZoomIn } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import type { Exercise, RecallResponse, SecondaryProbe } from '../../domain/core/types';
import { emptyResponse } from '../../domain/evaluation/evaluate';
import { formatSeconds } from '../../domain/stats/dates';
import { Icon } from '../../ui/components/Icon';
import { Button, IconButton, Row, T } from '../../ui/components/primitives';
import { CountdownBar, useAnimationsEnabled } from '../../ui/components/Progress';
import { haptic, playSound } from '../../ui/feedback';
import { useTheme } from '../../ui/theme/ThemeContext';
import { FONTS, RADIUS, SPACE } from '../../ui/theme/tokens';
import type { RoundInput } from '../session/sessionEngine';
import { DisplayView } from './DisplayView';
import { GridPlaceRecall, GridRecall, KeypadRecall, OrderedPickRecall, ProbesRecall, QuestionsRecall, SetSelectRecall, TextRecall } from './RecallViews';

type Phase = 'ready' | 'countdown' | 'presenting' | 'retention' | 'recall';

interface Props {
  exercise: Exercise;
  label: string;
  progressText: string;
  busy: boolean;
  onSubmit: (input: Omit<RoundInput, 'now'>) => void;
  onExit: () => void;
}

const wait = (ms: number, signal: { cancelled: boolean }) =>
  new Promise<void>((resolve) => {
    if (ms <= 0 || signal.cancelled) return resolve();
    setTimeout(resolve, ms);
  });

export function ExerciseRunner({ exercise, label, progressText, busy, onSubmit, onExit }: Props) {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  const animations = useAnimationsEnabled();
  const [phase, setPhase] = useState<Phase>('ready');
  const [count, setCount] = useState(3);
  const [stepIndex, setStepIndex] = useState(-1);
  const [visible, setVisible] = useState(false);
  const [probe, setProbe] = useState<SecondaryProbe | null>(null);
  const [interrupted, setInterrupted] = useState(false);
  const [tapFlash, setTapFlash] = useState(false);

  const signal = useRef({ cancelled: false });
  const secondaryAnswers = useRef<Array<boolean | null>>([]);
  const probeResolver = useRef<((v: boolean | null) => void) | null>(null);
  const repeatTaps = useRef<Set<number>>(new Set());
  const currentStep = useRef(-1);
  const presentationStart = useRef(0);
  const recallStart = useRef(0);
  const response = useRef<RecallResponse>(emptyResponse(exercise));
  const submitted = useRef(false);

  const params = exercise.spec.params;
  const isRepeat = exercise.recall.type === 'repeat-detect';

  const submit = useCallback(
    (timedOut: boolean) => {
      if (submitted.current) return;
      submitted.current = true;
      const now = Date.now();
      const isRepeatTask = exercise.recall.type === 'repeat-detect';
      onSubmit({
        response: isRepeatTask ? { type: 'repeat-detect', tappedSteps: [...repeatTaps.current].sort((a, b) => a - b) } : response.current,
        responseTimeMs: isRepeatTask ? 0 : now - recallStart.current,
        timedOut,
        secondaryAnswers: secondaryAnswers.current,
        presentationMs: (isRepeatTask ? now : recallStart.current) - presentationStart.current,
      });
    },
    [exercise, onSubmit],
  );

  const run = useCallback(async () => {
    const sig = { cancelled: false };
    signal.current = sig;
    submitted.current = false;
    secondaryAnswers.current = [];
    repeatTaps.current = new Set();
    response.current = emptyResponse(exercise);
    setInterrupted(false);
    setPhase('countdown');
    for (let c = 3; c >= 1; c--) {
      if (sig.cancelled) return;
      setCount(c);
      playSound('tick');
      await wait(600, sig);
    }
    if (sig.cancelled) return;
    setPhase('presenting');
    presentationStart.current = Date.now();
    for (let i = 0; i < exercise.steps.length; i++) {
      const step = exercise.steps[i];
      if (sig.cancelled) return;
      currentStep.current = i;
      setStepIndex(i);
      setVisible(true);
      await wait(step.durationMs, sig);
      setVisible(false);
      await wait(step.gapMs, sig);
      if (step.secondary && !sig.cancelled) {
        const answer = await new Promise<boolean | null>((resolve) => {
          probeResolver.current = resolve;
          setProbe(step.secondary!);
          setTimeout(() => resolve(null), step.secondary!.windowMs);
        });
        probeResolver.current = null;
        setProbe(null);
        secondaryAnswers.current.push(answer);
        await wait(Math.max(150, params.isiMs), sig);
      }
    }
    if (sig.cancelled) return;
    currentStep.current = -1;
    if (exercise.recall.type === 'repeat-detect') {
      recallStart.current = Date.now();
      submit(false);
      return;
    }
    setPhase('retention');
    await wait(Math.max(400, params.retentionDelayMs), sig);
    if (sig.cancelled) return;
    recallStart.current = Date.now();
    setPhase('recall');
  }, [exercise, params.isiMs, params.retentionDelayMs, submit]);

  // Cada ejercicio monta un ejecutor nuevo (key en la pantalla de sesión);
  // al desmontar se cancela cualquier presentación en curso.
  useEffect(() => {
    const sig = signal;
    return () => {
      sig.current.cancelled = true;
    };
  }, []);

  // Si la app pasa a segundo plano durante la presentación, la ronda no es válida.
  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => {
      if (state !== 'active' && (phase === 'countdown' || phase === 'presenting' || phase === 'retention')) {
        signal.current.cancelled = true;
        probeResolver.current?.(null);
        setPhase('ready');
        setVisible(false);
        setProbe(null);
        setInterrupted(true);
      }
    });
    return () => sub.remove();
  }, [phase]);

  // Tiempo límite de respuesta.
  useEffect(() => {
    if (phase !== 'recall' || !params.responseTimeLimitMs) return;
    const id = setTimeout(() => {
      haptic('error');
      submit(true);
    }, params.responseTimeLimitMs);
    return () => clearTimeout(id);
  }, [phase, params.responseTimeLimitMs, submit]);

  const onChange = useCallback((r: RecallResponse) => {
    response.current = r;
  }, []);

  const answerProbe = (v: boolean) => {
    haptic('selection');
    probeResolver.current?.(v);
  };

  const tapRepeat = () => {
    if (currentStep.current < 0) return;
    haptic('medium');
    repeatTaps.current.add(currentStep.current);
    setTapFlash(true);
    setTimeout(() => setTapFlash(false), 180);
  };

  const step = stepIndex >= 0 ? exercise.steps[stepIndex] : null;
  const animateStimulus = animations && (step?.durationMs ?? 0) >= 450;

  return (
    <View style={{ flex: 1, backgroundColor: t.bg, paddingTop: insets.top }}>
      <View style={styles.topBar}>
        <IconButton icon="close" label="Salir de la sesión" onPress={onExit} />
        <View style={{ flex: 1, alignItems: 'center' }}>
          <T variant="caption" tone="muted" numberOfLines={1}>
            {progressText}
          </T>
          <T variant="small" numberOfLines={1} style={{ fontFamily: FONTS.bodySemibold }}>
            {exercise.title} · {label}
          </T>
        </View>
        <View style={{ width: 40 }} />
      </View>

      {phase === 'ready' ? (
        <>
          <ScrollView style={{ flex: 1 }} contentContainerStyle={{ flexGrow: 1, justifyContent: 'center', paddingVertical: SPACE.lg }}>
            <Animated.View entering={animations ? FadeIn : undefined} style={{ alignItems: 'center', paddingHorizontal: SPACE.xl, gap: SPACE.lg }}>
              {interrupted ? (
                <View style={[styles.notice, { backgroundColor: t.warningSoft }]}>
                  <Icon name="info" size={18} color={t.warning} />
                  <T variant="small" style={{ flex: 1 }}>
                    La ronda se interrumpió al salir de la app. Empieza de nuevo cuando quieras.
                  </T>
                </View>
              ) : null}
              <T variant="title" style={{ textAlign: 'center' }}>
                {exercise.title}
              </T>
              <T tone="muted" style={{ textAlign: 'center' }}>
                {exercise.instructions}
              </T>
              <Row gap={SPACE.sm} style={{ flexWrap: 'wrap', justifyContent: 'center' }}>
                <Spec icon="layers" text={`${params.itemCount} elementos`} />
                <Spec icon="eye" text={`${formatSeconds(params.exposureMs)} por elemento`} />
                {params.responseTimeLimitMs ? (
                  <Spec icon="clock" text={`${Math.round(params.responseTimeLimitMs / 1000)} s para responder`} />
                ) : (
                  <Spec icon="clock" text="Sin límite" />
                )}
                {exercise.steps.some((s) => s.secondary) ? <Spec icon="bolt" text="Con tarea secundaria" /> : null}
              </Row>
              {exercise.steps.some((s) => s.secondary) ? (
                <T variant="small" tone="muted" style={{ textAlign: 'center' }}>
                  Entre elemento y elemento aparecerán preguntas rápidas (¿par?, ¿suma correcta?). Respóndelas sin perder la secuencia.
                </T>
              ) : null}
            </Animated.View>
          </ScrollView>
          <View style={{ padding: SPACE.lg, paddingBottom: insets.bottom + SPACE.md }}>
            <Button label="Comenzar" icon="play" onPress={run} />
          </View>
        </>
      ) : null}

      {phase === 'countdown' ? (
        <View style={styles.center}>
          <Animated.Text
            key={count}
            entering={animations ? ZoomIn.duration(250) : undefined}
            style={{ fontFamily: FONTS.displayBold, fontSize: 96, color: t.accent }}
            accessibilityLiveRegion="assertive"
          >
            {count}
          </Animated.Text>
        </View>
      ) : null}

      {phase === 'presenting' ? (
        <View style={styles.center}>
          <View style={[styles.stage, { backgroundColor: t.stimulusBg, borderColor: tapFlash ? t.accent : t.border }]}>
            {visible && step ? (
              animateStimulus ? (
                <Animated.View
                  key={stepIndex}
                  entering={FadeIn.duration(120)}
                  exiting={FadeOut.duration(80)}
                  style={{ alignItems: 'center', alignSelf: 'stretch' }}
                >
                  <DisplayView display={step.display} />
                </Animated.View>
              ) : (
                <View key={stepIndex} style={{ alignItems: 'center', alignSelf: 'stretch' }}>
                  <DisplayView display={step.display} />
                </View>
              )
            ) : null}
          </View>
          <Row gap={6} style={{ marginTop: SPACE.lg, flexWrap: 'wrap', justifyContent: 'center', paddingHorizontal: SPACE.lg }}>
            {exercise.steps.length > 1 &&
              exercise.steps.length <= 40 &&
              exercise.steps.map((_, i) => (
                <View key={i} style={{ width: 6, height: 6, borderRadius: 3, backgroundColor: i <= stepIndex ? t.accent : t.borderStrong }} />
              ))}
          </Row>
          {isRepeat ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Repetida"
              onPress={tapRepeat}
              style={({ pressed }) => [styles.repeatButton, { backgroundColor: pressed ? t.accentSoft : t.accent }]}
            >
              <T variant="heading" tone="onAccent">
                Repetida
              </T>
            </Pressable>
          ) : null}
          {probe ? (
            <Animated.View
              entering={animations ? FadeIn.duration(120) : undefined}
              style={[styles.probe, { backgroundColor: t.surfaceRaised, borderColor: t.ion, bottom: insets.bottom + SPACE.xl }]}
            >
              <T variant="caption" tone="ion">
                Tarea secundaria
              </T>
              <T variant="title" style={{ textAlign: 'center' }} accessibilityLiveRegion="assertive">
                {probe.prompt}
              </T>
              <Row gap={SPACE.md} style={{ alignSelf: 'stretch' }}>
                <Button label="No" variant="secondary" icon="cross" onPress={() => answerProbe(false)} style={{ flex: 1 }} />
                <Button label="Sí" variant="secondary" icon="check" onPress={() => answerProbe(true)} style={{ flex: 1 }} />
              </Row>
              <View style={{ alignSelf: 'stretch' }}>
                <CountdownBar durationMs={probe.windowMs} running color={t.ion} />
              </View>
            </Animated.View>
          ) : null}
        </View>
      ) : null}

      {phase === 'retention' ? (
        <View style={[styles.center, { gap: SPACE.md, paddingHorizontal: SPACE.xxl }]}>
          <T variant="heading">Retén la información…</T>
          <T tone="muted" style={{ textAlign: 'center' }}>
            {exercise.recallPrompt}
          </T>
          <View style={{ alignSelf: 'stretch', marginTop: SPACE.md }}>
            <CountdownBar durationMs={Math.max(400, params.retentionDelayMs)} running color={t.ion} />
          </View>
        </View>
      ) : null}

      {phase === 'recall' ? (
        <View style={{ flex: 1 }}>
          {params.responseTimeLimitMs ? (
            <View style={{ paddingHorizontal: SPACE.lg }}>
              <CountdownBar durationMs={params.responseTimeLimitMs} running color={t.accent} />
            </View>
          ) : null}
          <Animated.ScrollView
            entering={animations ? FadeIn.duration(200) : undefined}
            contentContainerStyle={{ padding: SPACE.lg, gap: SPACE.lg, paddingBottom: SPACE.xxl }}
            keyboardShouldPersistTaps="handled"
          >
            <T variant="heading">{exercise.recallPrompt}</T>
            <RecallSwitch exercise={exercise} onChange={onChange} onComplete={() => submit(false)} />
          </Animated.ScrollView>
          <View style={{ padding: SPACE.lg, paddingBottom: insets.bottom + SPACE.md, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: t.border }}>
            <Button label="Comprobar" icon="check" loading={busy} onPress={() => submit(false)} />
          </View>
        </View>
      ) : null}
    </View>
  );
}

function Spec({ icon, text }: { icon: 'layers' | 'eye' | 'clock' | 'bolt'; text: string }) {
  const t = useTheme();
  return (
    <View style={[styles.spec, { backgroundColor: t.surface, borderColor: t.border }]}>
      <Icon name={icon} size={15} color={t.textMuted} />
      <T variant="small" tone="muted">
        {text}
      </T>
    </View>
  );
}

function RecallSwitch({ exercise, onChange, onComplete }: { exercise: Exercise; onChange: (r: RecallResponse) => void; onComplete: () => void }) {
  const task = exercise.recall;
  switch (task.type) {
    case 'keypad':
      return <KeypadRecall task={task} onChange={onChange} />;
    case 'ordered-pick':
      return <OrderedPickRecall task={task} onChange={onChange} />;
    case 'set-select':
      return <SetSelectRecall task={task} onChange={onChange} />;
    case 'grid':
      return <GridRecall task={task} onChange={onChange} />;
    case 'grid-place':
      return <GridPlaceRecall task={task} onChange={onChange} />;
    case 'probes':
      return <ProbesRecall task={task} onChange={onChange} onComplete={onComplete} />;
    case 'text-recall':
      return <TextRecall task={task} onChange={onChange} />;
    case 'questions':
      return <QuestionsRecall task={task} onChange={onChange} />;
    case 'repeat-detect':
      return null;
  }
}

const styles = StyleSheet.create({
  topBar: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: SPACE.lg, paddingVertical: SPACE.sm, gap: SPACE.md },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  stage: { width: '90%', minHeight: 300, borderRadius: RADIUS.xl, borderWidth: 1, alignItems: 'center', justifyContent: 'center', padding: SPACE.lg },
  notice: { flexDirection: 'row', gap: SPACE.sm, alignItems: 'center', padding: SPACE.md, borderRadius: RADIUS.md },
  spec: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    borderWidth: StyleSheet.hairlineWidth,
    borderRadius: RADIUS.pill,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  repeatButton: { marginTop: SPACE.xl, width: '80%', height: 64, borderRadius: RADIUS.lg, alignItems: 'center', justifyContent: 'center' },
  probe: {
    position: 'absolute',
    left: SPACE.lg,
    right: SPACE.lg,
    borderRadius: RADIUS.xl,
    borderWidth: 1.5,
    padding: SPACE.lg,
    gap: SPACE.md,
    alignItems: 'center',
  },
});
