import { useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, FadeInDown, ZoomIn } from 'react-native-reanimated';
import { SafeAreaView } from 'react-native-safe-area-context';

import { api, errorText } from '../../api/client';
import type { ExamResult, ExamStart } from '../../api/types';
import { Backdrop } from '../../components/Ambient';
import { Icon } from '../../components/Icon';
import { Nova } from '../../components/Nova';
import { AchievementToast, XpBurst } from '../../components/Reward';
import { Glass, GlowButton, haptic, NovaSays, Progress } from '../../components/ui';
import { LabWorkspace } from '../../features/lab/LabWorkspace';
import { useSession } from '../../state/session';
import { C, glow, S, T } from '../../theme';

const mmss = (s: number) => `${Math.floor(Math.max(0, s) / 60)}:${String(Math.max(0, s) % 60).padStart(2, '0')}`;
type Status = 'todo' | 'ok' | 'bad';

/**
 * Territory exam (GAME_DESIGN_2, stage 2): timed, no hints and no coaching. Each task is graded by the server on the
 * visible and the hidden datasets; the player only learns whether it holds. Passing it, with every examined competency
 * at the mastery threshold, promotes the player to Junior SQL Developer.
 */
export default function ExamScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const { reload } = useSession();
  const [phase, setPhase] = useState<'intro' | 'work' | 'result'>('intro');
  const [exam, setExam] = useState<ExamStart | null>(null);
  const [result, setResult] = useState<ExamResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const close = () => (router.canGoBack() ? router.back() : router.dismissTo('/hq'));
  const start = async () => {
    setBusy(true);
    try {
      setExam(await api.startExam(id));
      setPhase('work');
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1 }}>
      <Backdrop glowY={0.0} />
      <SafeAreaView style={{ flex: 1 }}>
        <View style={styles.top}>
          <Pressable onPress={close} hitSlop={12} style={styles.close} accessibilityRole="button" accessibilityLabel="Salir del examen">
            <Icon name="close" color={C.mist} />
          </Pressable>
          <View style={{ flex: 1 }}>
            <Text style={T.label}>SQL CITY · EVALUACIÓN</Text>
            <Text style={T.heading}>Examen de SQL City</Text>
          </View>
        </View>
        {phase === 'intro' && (
          <ScrollView contentContainerStyle={[styles.scroll, { gap: S.lg }]}>
            <Animated.View entering={ZoomIn.duration(400)} style={{ alignItems: 'center' }}>
              <Nova size={110} expression="explain" materialize />
            </Animated.View>
            <NovaSays
              expression="explain"
              text="Llegó el momento de demostrar lo que sabes. En el examen no hay pistas ni explicaciones: solo tú, tu laboratorio y el motor."
            />
            <Glass style={{ gap: S.sm }}>
              <Text style={[T.label, { color: C.cyan }]}>REGLAS</Text>
              {[
                '6 tareas: filtros, NULL, agrupar, JOIN y cambios de datos',
                '15 minutos en total',
                'Apruebas con 5 de 6',
                'Cada entrega se comprueba en tu base y en 2 bases ocultas',
                'Cada intento trae tareas nuevas',
                'Para ascender a Junior SQL Developer necesitas aprobar y llegar al 90 % de dominio',
              ].map((r) => (
                <Text key={r} style={T.body}>
                  ▸ {r}
                </Text>
              ))}
            </Glass>
            {err && <NovaSays expression="concerned" text={err === 'Aún no has desbloqueado esto.' ? 'El examen se abre al terminar las cinco lecciones de SQL City.' : err} />}
            <GlowButton label="Empezar examen" onPress={start} loading={busy} testID="exam-start" />
            <GlowButton label="Ahora no" variant="secondary" onPress={close} />
          </ScrollView>
        )}
        {phase === 'work' && exam && (
          <Work
            exam={exam}
            onFinished={(r) => {
              setResult(r);
              setPhase('result');
              reload();
            }}
          />
        )}
        {phase === 'result' && result && <Result r={result} onExit={close} />}
      </SafeAreaView>
    </View>
  );
}

function Work({ exam, onFinished }: { exam: ExamStart; onFinished: (r: ExamResult) => void }) {
  const started = useRef(Date.now());
  const [now, setNow] = useState(Date.now());
  const [cur, setCur] = useState(0);
  const [status, setStatus] = useState<Record<string, Status>>({});
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<'answer' | 'finish' | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [confirm, setConfirm] = useState(false);
  const finishing = useRef(false);

  const left = exam.exam.time_limit_s - Math.floor((now - started.current) / 1000);
  const task = exam.tasks[cur];

  const finish = useCallback(async () => {
    if (finishing.current) return;
    finishing.current = true;
    setBusy('finish');
    try {
      onFinished(await api.finishExam(exam.attempt_id));
    } catch (e) {
      finishing.current = false;
      setMsg({ ok: false, text: errorText(e) });
      setBusy(null);
    }
  }, [exam.attempt_id, onFinished]);

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    if (left <= 0) finish(); // time is up: hand in what there is
  }, [left, finish]);

  const answer = async (sql: string) => {
    if (!sql.trim()) return;
    setBusy('answer');
    setMsg(null);
    try {
      const r = await api.examAnswer(exam.attempt_id, task.id, sql);
      setStatus((s) => ({ ...s, [task.id]: r.correct ? 'ok' : 'bad' }));
      if (r.correct) haptic.ok();
      else haptic.warn();
      setMsg({
        ok: r.correct,
        text: r.correct
          ? `Correcta en ${r.checks.length} de ${r.checks.length} bases de datos.`
          : 'No es correcta. Puedes corregirla y volver a entregarla mientras quede tiempo.',
      });
    } catch (e) {
      setMsg({ ok: false, text: errorText(e) });
    } finally {
      setBusy(null);
    }
  };

  const answered = exam.tasks.filter((t) => status[t.id]).length;
  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
      <View style={styles.hud}>
        <View style={styles.hudItem} testID="exam-timer">
          <Icon name="clock" size={16} color={left < 120 ? C.warning : C.cyan} />
          <Text style={[styles.hudText, left < 120 && { color: C.warning }]}>{mmss(left)}</Text>
        </View>
        <Text style={T.label}>
          {answered}/{exam.tasks.length} entregadas · apruebas con {exam.exam.pass_mark}
        </Text>
      </View>
      <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
        <View style={styles.tabs}>
          {exam.tasks.map((t, k) => {
            const st = status[t.id] ?? 'todo';
            return (
              <Pressable
                key={t.id}
                onPress={() => (haptic.tap(), setCur(k), setMsg(null))}
                accessibilityRole="tab"
                accessibilityState={{ selected: k === cur }}
                accessibilityLabel={`Tarea ${k + 1}`}
                testID={`exam-task-${k + 1}`}
                style={[styles.tab, k === cur && styles.tabOn, st === 'ok' && { borderColor: C.success }, st === 'bad' && { borderColor: C.danger }]}
              >
                <Text style={[styles.tabText, k === cur && { color: C.void }]}>{st === 'ok' ? '✓' : st === 'bad' ? '✗' : k + 1}</Text>
              </Pressable>
            );
          })}
        </View>
        <Animated.View key={task.id} entering={FadeIn.duration(200)}>
          <Glass accent={C.cyan} style={{ gap: 6, marginBottom: S.md }}>
            <Text style={[T.label, { color: C.cyan }]}>
              TAREA {cur + 1} · {task.title.toUpperCase()}
            </Text>
            <Text style={T.body} testID="exam-task-text">
              {task.text}
            </Text>
          </Glass>
        </Animated.View>
        {msg && (
          <Animated.View entering={FadeInDown} style={{ marginBottom: S.md }}>
            <Glass accent={msg.ok ? C.success : C.warning} testID={msg.ok ? 'exam-ok' : 'exam-bad'}>
              <Text style={[T.body, { color: msg.ok ? C.success : C.warning }]}>{msg.text}</Text>
            </Glass>
          </Animated.View>
        )}
        <LabWorkspace
          key={task.id}
          labId={exam.lab.id}
          initialSql={drafts[task.id] ?? ''}
          onSqlChange={(v) => setDrafts((d) => ({ ...d, [task.id]: v }))}
          actions={(sql) => <GlowButton label="Entregar tarea" variant="success" small onPress={() => answer(sql)} loading={busy === 'answer'} testID="exam-answer" />}
        />
        <View style={{ marginTop: S.xl, gap: S.sm }}>
          {confirm ? (
            <Glass style={{ gap: S.sm }}>
              <Text style={T.body}>
                {answered < exam.tasks.length
                  ? `Te quedan ${exam.tasks.length - answered} tareas sin entregar: cuentan como falladas. ¿Terminar igualmente?`
                  : '¿Entregar el examen? No podrás cambiar más respuestas.'}
              </Text>
              <GlowButton label="Sí, terminar" variant="success" onPress={finish} loading={busy === 'finish'} testID="exam-finish-yes" />
              <GlowButton label="Seguir trabajando" variant="secondary" onPress={() => setConfirm(false)} />
            </Glass>
          ) : (
            <GlowButton label="Terminar examen" variant="secondary" onPress={() => setConfirm(true)} testID="exam-finish" />
          )}
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

function Result({ r, onExit }: { r: ExamResult; onExit: () => void }) {
  const router = useRouter();
  const { profile } = useSession();
  const compName = (k: string) => profile?.competencies.find((c) => c.id === k)?.name ?? k;
  const color = r.passed ? C.success : C.warning;
  return (
    <ScrollView contentContainerStyle={[styles.scroll, { gap: S.lg }]}>
      {r.passed ? <XpBurst xp={r.xp} title="Examen aprobado" /> : (
        <Animated.View entering={ZoomIn} style={{ alignItems: 'center', gap: S.sm }}>
          <Nova size={110} expression="concerned" />
          <Text style={T.title}>Todavía no</Text>
        </Animated.View>
      )}
      {r.rank_up && (
        <Animated.View entering={ZoomIn.delay(500).duration(500)}>
          <Glass accent={C.cyan} style={[{ alignItems: 'center', gap: 6, paddingVertical: S.xl }, glow(C.cyan, 26, 0.35)]} testID="rank-up">
            <Text style={[T.label, { color: C.cyan, letterSpacing: 2 }]}>NUEVO PUESTO</Text>
            <Text style={[T.display, { fontSize: 28, textAlign: 'center' }]}>{r.rank}</Text>
          </Glass>
        </Animated.View>
      )}
      <Animated.View entering={FadeInDown.delay(300)} style={{ flexDirection: 'row', gap: S.md }}>
        <Glass style={[styles.scoreBox, { borderColor: color }]} testID="exam-score">
          <Text style={[styles.score, { color }]}>
            {r.correct}/{r.total}
          </Text>
          <Text style={T.label}>aprobado con {r.pass_mark}</Text>
        </Glass>
        <Glass style={{ flex: 1, gap: 6, justifyContent: 'center' }}>
          {r.tasks.map((t, k) => (
            <View key={t.id} style={{ flexDirection: 'row', gap: S.sm, alignItems: 'center' }}>
              <Icon name={t.correct ? 'check' : 'close'} size={16} color={t.correct ? C.success : C.danger} />
              <Text style={[T.small, { color: t.correct ? C.ice : C.mist, flex: 1 }]} numberOfLines={1}>
                {k + 1}. {t.title}
                {!t.answered ? ' (sin entregar)' : ''}
              </Text>
            </View>
          ))}
        </Glass>
      </Animated.View>
      <Animated.View entering={FadeInDown.delay(500)}>
        <Glass style={{ gap: S.md }}>
          <Text style={[T.label, { color: C.cyan }]}>DOMINIO PARA ASCENDER (meta {Math.round(r.threshold * 100)} %)</Text>
          {Object.entries(r.mastery).map(([k, v]) => (
            <View key={k} style={{ gap: 4 }}>
              <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
                <Text style={T.small}>{compName(k)}</Text>
                <Text style={T.label}>{Math.round(v * 100)} %</Text>
              </View>
              <Progress value={v} target={r.threshold} color={v >= r.threshold ? C.success : C.cyan} height={6} />
            </View>
          ))}
        </Glass>
      </Animated.View>
      {r.achievements.map((a, k) => (
        <AchievementToast key={a.code} title={a.title} delay={800 + k * 250} />
      ))}
      <NovaSays expression={r.coach.expression} text={r.coach.text} testID="exam-coach" />
      <GlowButton label="Volver al HQ" onPress={() => router.dismissTo('/hq')} testID="back-hq" />
      <GlowButton label="Ver mi perfil" variant="secondary" onPress={() => router.dismissTo('/profile')} />
      <GlowButton label="Cerrar" variant="ghost" onPress={onExit} />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  top: { flexDirection: 'row', alignItems: 'center', gap: S.sm, paddingHorizontal: S.lg, paddingVertical: S.sm, borderBottomWidth: 1, borderBottomColor: C.edge },
  close: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  scroll: { padding: S.xl, paddingBottom: 80 },
  hud: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: S.xl, paddingVertical: S.sm, borderBottomWidth: 1, borderBottomColor: C.edge },
  hudItem: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  hudText: { color: C.ice, fontWeight: '800', fontSize: 16, fontVariant: ['tabular-nums'] },
  tabs: { flexDirection: 'row', gap: S.sm, marginBottom: S.md },
  tab: { flex: 1, minHeight: 44, borderRadius: 12, borderWidth: 1.5, borderColor: C.edgeStrong, alignItems: 'center', justifyContent: 'center' },
  tabOn: { backgroundColor: C.cyan, borderColor: C.cyan },
  tabText: { color: C.ice, fontWeight: '800', fontSize: 15 },
  scoreBox: { width: 130, alignItems: 'center', justifyContent: 'center', gap: 4, borderWidth: 1.5 },
  score: { fontSize: 44, fontWeight: '900' },
});
