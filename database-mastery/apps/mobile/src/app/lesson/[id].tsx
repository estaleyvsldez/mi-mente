import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, FadeInDown, FadeInRight } from 'react-native-reanimated';
import { SafeAreaView } from 'react-native-safe-area-context';

import { api, engineName, errorText } from '../../api/client';
import type { AchievementRef, CheckResult, ExecResult, Lesson, ResultSet, Step } from '../../api/types';
import { Backdrop } from '../../components/Ambient';
import { DataTable, type Mark } from '../../components/DataTable';
import { Icon } from '../../components/Icon';
import { Nova } from '../../components/Nova';
import { AchievementToast, XpBurst } from '../../components/Reward';
import { Glass, GlowButton, haptic, NovaSays, Progress } from '../../components/ui';
import { ResultPanel } from '../../features/lab/LabWorkspace';
import { SqlEditor } from '../../features/lab/SqlEditor';
import { ConceptVisual } from '../../features/lesson/Visuals';
import { QueryBuilder } from '../../features/lesson/QueryBuilder';
import { ExperimentStep, GroupStep, LinkStep } from '../../features/lesson/CitySteps';
import { useSession } from '../../state/session';
import { C, S, T } from '../../theme';

/**
 * Lesson player (GAME_DESIGN_2 §5): one idea per screen, NOVA explains, the player manipulates real data, and every
 * answer is checked by the server. "Continuar" only unlocks once an interactive step is solved.
 */
export default function LessonScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const { reload } = useSession();
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [lab, setLab] = useState<string | null>(null);
  const [i, setI] = useState(0);
  const [solved, setSolved] = useState<Record<string, boolean>>({});
  const [fb, setFb] = useState<CheckResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [reward, setReward] = useState<{ xp: number; achievements: AchievementRef[] } | null>(null);
  const [finishing, setFinishing] = useState(false);
  const labRef = useRef<string | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [l, lb] = await Promise.all([api.lesson(id), api.createLab('retail')]);
        if (!alive) return void api.deleteLab(lb.id).catch(() => {});
        setLesson(l);
        setLab(lb.id);
        labRef.current = lb.id;
      } catch (e) {
        setErr(errorText(e));
      }
    })();
    return () => {
      alive = false;
      if (labRef.current) api.deleteLab(labRef.current).catch(() => {});
    };
  }, [id]);

  if (err) {
    return (
      <Shell onClose={() => router.back()}>
        <NovaSays expression="concerned" text={`No he podido preparar la lección: ${err}`} />
      </Shell>
    );
  }
  if (!lesson || !lab) {
    return (
      <Shell onClose={() => router.back()}>
        <View style={{ alignItems: 'center', marginTop: 80, gap: S.md }}>
          <Nova size={100} expression="thinking" materialize />
          <Text style={T.small}>Preparando tu base de datos…</Text>
        </View>
      </Shell>
    );
  }

  const step = lesson.steps[i];
  const interactive = ['tap_column', 'tap_row', 'choice', 'builder', 'sql', 'experiment', 'group', 'link'].includes(step.type);
  const canNext = !interactive || solved[step.id];
  const onChecked = (r: CheckResult) => {
    setFb(r);
    if (r.correct) {
      haptic.ok();
      setSolved((s) => ({ ...s, [step.id]: true }));
    } else haptic.warn();
  };
  const markSolved = () => setSolved((s) => ({ ...s, [step.id]: true }));
  const next = () => {
    setFb(null);
    setI((v) => Math.min(v + 1, lesson.steps.length - 1));
  };
  const complete = async () => {
    setFinishing(true);
    try {
      const r = await api.completeLesson(lesson.id);
      haptic.ok();
      setReward(r);
      reload();
    } catch (e) {
      setFb({ correct: false, expression: 'concerned', text: errorText(e) });
    } finally {
      setFinishing(false);
    }
  };

  if (reward) {
    return (
      <Shell onClose={() => router.back()}>
        <View style={{ gap: S.xl, marginTop: S.xl }}>
          <XpBurst xp={reward.xp} title={`Lección completada: ${lesson.title}`} />
          {reward.achievements.map((a, k) => (
            <AchievementToast key={a.code} title={a.title} delay={600 + k * 300} />
          ))}
          <NovaSays expression="happy" text={AFTER[lesson.id]?.say ?? '¡Buen trabajo!'} />
          {AFTER[lesson.id] && <GlowButton label={AFTER[lesson.id].label} onPress={() => router.replace(AFTER[lesson.id].href)} testID="to-mission" />}
          <GlowButton label="Volver al HQ" variant="secondary" onPress={() => router.dismissTo('/hq')} />
        </View>
      </Shell>
    );
  }

  const expression = fb ? fb.expression : step.expression;
  return (
    <Shell onClose={() => router.back()} progress={(i + (canNext ? 1 : 0.4)) / lesson.steps.length} label={`${i + 1} / ${lesson.steps.length}`}>
      <Animated.View key={step.id} entering={FadeInRight.duration(280)} style={{ gap: S.lg }}>
        <NovaSays text={step.text} expression={fb ? expression : step.expression} testID="nova-text" />
        <StepBody lessonId={lesson.id} step={step} lab={lab} onChecked={onChecked} onSolved={markSolved} solved={!!solved[step.id]} />
        {fb && (
          <Animated.View entering={FadeInDown.duration(220)}>
            <Glass accent={fb.correct ? C.success : C.warning} style={{ flexDirection: 'row', gap: S.md, alignItems: 'flex-start' }} testID={fb.correct ? 'fb-ok' : 'fb-bad'}>
              <Nova size={44} expression={fb.expression} />
              <View style={{ flex: 1, gap: 4 }}>
                <Text style={[T.label, { color: fb.correct ? C.success : C.warning }]}>{fb.correct ? 'CORRECTO' : 'CASI'}</Text>
                <Text style={T.body}>{fb.text}</Text>
                {fb.checks && <Text style={T.label}>Comprobado en {fb.checks.map((c) => `${c.dataset === 'visible' ? 'tu base' : c.dataset} ${c.ok ? '✓' : '✗'}`).join(' · ')}</Text>}
              </View>
            </Glass>
          </Animated.View>
        )}
        {step.type === 'summary' ? (
          <GlowButton label="Completar lección" onPress={complete} loading={finishing} variant="success" testID="complete" />
        ) : (
          <GlowButton label={canNext ? 'Continuar' : 'Resuelve el reto para continuar'} onPress={next} disabled={!canNext} testID="next" />
        )}
      </Animated.View>
    </Shell>
  );
}

function Shell({ children, onClose, progress, label }: { children: React.ReactNode; onClose: () => void; progress?: number; label?: string }) {
  return (
    <View style={{ flex: 1 }}>
      <Backdrop glowY={0.05} />
      <SafeAreaView style={{ flex: 1 }}>
        <View style={styles.top}>
          <Pressable onPress={onClose} hitSlop={12} accessibilityRole="button" accessibilityLabel="Salir de la lección" style={styles.close}>
            <Icon name="close" color={C.mist} />
          </Pressable>
          <View style={{ flex: 1 }}>{progress != null && <Progress value={progress} height={6} />}</View>
          {label && <Text style={T.label}>{label}</Text>}
        </View>
        <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
          <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
            {children}
          </ScrollView>
        </KeyboardAvoidingView>
      </SafeAreaView>
    </View>
  );
}

function useRows(lab: string, sql: string | undefined) {
  const [rs, setRs] = useState<ResultSet | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (!sql) return;
    api
      .execute(lab, sql)
      .then((r) => (r.ok && r.result ? setRs(r.result) : setErr(r.error?.message ?? 'error')))
      .catch((e) => setErr(errorText(e)));
  }, [lab, sql]);
  return { rs, err };
}

// Where each lesson leads (the map unlocks the same order).
const AFTER: Record<string, { say: string; label: string; href: '/mission/sql-m1' | '/lesson/sql-l3' | '/lesson/sql-l4' | '/lesson/sql-l5' | '/exam/sql-exam' }> = {
  'sql-l1': { say: 'Laura Méndez, de Global Retail, tiene un encargo para ti. ¿Lo aceptas?', label: 'Ir a la misión', href: '/mission/sql-m1' },
  'sql-l2': { say: 'Ya filtras como un profesional. Ahora toca resumir datos.', label: 'Siguiente lección', href: '/lesson/sql-l3' },
  'sql-l3': { say: 'Ya cuentas y agrupas. Ahora, unir tablas.', label: 'Siguiente lección', href: '/lesson/sql-l4' },
  'sql-l4': { say: 'Ya conectas tablas. Última lección: cambiar datos con seguridad.', label: 'Siguiente lección', href: '/lesson/sql-l5' },
  'sql-l5': { say: 'Has terminado las lecciones de SQL City. Cuando quieras, preséntate al examen.', label: 'Ir al examen', href: '/exam/sql-exam' },
};
const RETAIL_IDS = ['clientes', 'pedidos', 'productos', 'id', 'nombre', 'ciudad', 'telefono', 'gasto_total', 'cliente_id', 'producto_id', 'fecha', 'cantidad', 'precio', 'stock', 'categoria', 'email', 'fecha_alta'];

function StepBody({
  lessonId,
  step,
  lab,
  onChecked,
  onSolved,
  solved,
}: {
  lessonId: string;
  step: Step;
  lab: string;
  onChecked: (r: CheckResult) => void;
  onSolved: () => void;
  solved: boolean;
}) {
  const [pick, setPick] = useState<string | null>(null);
  const [bad, setBad] = useState<string | null>(null);
  const [sql, setSql] = useState(step.type === 'sql' ? step.starter : '');
  const [run, setRun] = useState<ExecResult | null>(null);
  const [busy, setBusy] = useState<'run' | 'check' | null>(null);
  const { rs, err } = useRows(lab, step.type === 'table' || step.type === 'tap_column' || step.type === 'tap_row' ? step.sql : undefined);

  const check = async (answer: unknown, key: string) => {
    setPick(key);
    try {
      const r = await api.check(lessonId, step.id, answer);
      setBad(r.correct ? null : key);
      onChecked(r);
      return r.correct;
    } catch (e) {
      onChecked({ correct: false, expression: 'concerned', text: errorText(e) });
      return false;
    }
  };

  switch (step.type) {
    case 'say':
      return step.visual ? <ConceptVisual kind={step.visual} /> : null;
    case 'table':
    case 'tap_column':
    case 'tap_row': {
      if (err) return <Text style={{ color: C.danger }}>{err}</Text>;
      if (!rs) return <Text style={T.small}>Consultando la base de datos…</Text>;
      const cols = rs.columns.map((c) => c.name);
      const colMarks: Record<string, Mark> = {};
      const rowMarks: Record<number, Mark> = {};
      if (step.type === 'tap_column' && pick) colMarks[pick] = bad === pick ? 'wrong' : 'pick';
      if (step.type === 'tap_row' && pick) rowMarks[Number(pick)] = bad === pick ? 'wrong' : 'hit';
      return (
        <Animated.View entering={FadeIn} style={{ gap: 6 }}>
          <DataTable
            columns={cols}
            rows={rs.rows}
            columnMarks={colMarks}
            rowMarks={rowMarks}
            onTapColumn={step.type === 'tap_column' && !solved ? (c) => (haptic.tap(), check(c, c)) : undefined}
            onTapRow={step.type === 'tap_row' && !solved ? (r, idx) => (haptic.tap(), setPick(String(idx)), check(String(r[0]), String(idx))) : undefined}
          />
          <Text style={T.label}>Datos reales · tabla clientes · {engineName()}</Text>
        </Animated.View>
      );
    }
    case 'choice':
      return (
        <View style={{ gap: S.sm }}>
          {step.options.map((o) => {
            const state = pick === o.id ? (bad === o.id ? 'bad' : solved ? 'ok' : 'pending') : null;
            return (
              <Pressable
                key={o.id}
                disabled={solved}
                onPress={() => (haptic.tap(), check(o.id, o.id))}
                accessibilityRole="button"
                testID={`opt-${o.id}`}
                style={[styles.opt, state === 'ok' && { borderColor: C.success, backgroundColor: 'rgba(56,232,160,0.12)' }, state === 'bad' && { borderColor: C.danger, backgroundColor: 'rgba(255,92,122,0.1)' }]}
              >
                <Text style={[T.mono, { fontSize: 16 }]}>{o.label}</Text>
              </Pressable>
            );
          })}
        </View>
      );
    case 'builder':
      return <QueryBuilder lessonId={lessonId} step={step} labId={lab} onChecked={onChecked} />;
    case 'sql':
      return (
        <View style={{ gap: S.md }}>
          <SqlEditor value={sql} onChange={setSql} identifiers={RETAIL_IDS} testID="lesson-sql" />
          <View style={{ flexDirection: 'row', gap: S.sm }}>
            <GlowButton
              label="Probar"
              variant="secondary"
              style={{ flex: 1 }}
              loading={busy === 'run'}
              onPress={async () => {
                setBusy('run');
                try {
                  setRun(await api.execute(lab, sql));
                } catch (e) {
                  onChecked({ correct: false, expression: 'concerned', text: errorText(e) });
                } finally {
                  setBusy(null);
                }
              }}
              testID="lesson-run"
            />
            <GlowButton
              label="Comprobar"
              style={{ flex: 1 }}
              disabled={solved}
              loading={busy === 'check'}
              onPress={async () => {
                setBusy('check');
                await check(sql, 'sql');
                setBusy(null);
              }}
              testID="lesson-check"
            />
          </View>
          {run && <ResultPanel res={run} />}
        </View>
      );
    case 'experiment':
      return <ExperimentStep step={step} lab={lab} onDone={onSolved} />;
    case 'group':
      return <GroupStep step={step} lab={lab} onDone={onSolved} />;
    case 'link':
      return <LinkStep step={step} solved={solved} onPick={(a) => check(a, a)} />;
    case 'summary':
      return (
        <Glass style={{ gap: S.md }}>
          {step.points.map((p, k) => (
            <Animated.View key={k} entering={FadeInDown.delay(200 + k * 250)} style={{ flexDirection: 'row', gap: S.sm }}>
              <Icon name="check" color={C.success} size={20} />
              <Text style={[T.body, { flex: 1 }]}>{p}</Text>
            </Animated.View>
          ))}
          <Text style={[T.small, { color: C.cyan }]}>{step.next}</Text>
        </Glass>
      );
  }
}

const styles = StyleSheet.create({
  top: { flexDirection: 'row', alignItems: 'center', gap: S.md, paddingHorizontal: S.lg, paddingVertical: S.sm },
  close: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  scroll: { padding: S.xl, paddingTop: S.md, paddingBottom: 60 },
  opt: { minHeight: 54, borderRadius: 14, borderWidth: 1, borderColor: C.edgeStrong, paddingHorizontal: S.lg, justifyContent: 'center', backgroundColor: 'rgba(47,123,255,0.08)' },
});
