import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, FadeInDown, FadeInLeft, FadeInUp } from 'react-native-reanimated';
import { SafeAreaView } from 'react-native-safe-area-context';

import { api, errorText } from '../../api/client';
import type { Coach, Hint, MissionStart, SubmitResult } from '../../api/types';
import { Backdrop } from '../../components/Ambient';
import { Icon } from '../../components/Icon';
import { Nova } from '../../components/Nova';
import { AchievementToast, XpBurst } from '../../components/Reward';
import { Chip, Glass, GlowButton, haptic, NovaSays, Progress } from '../../components/ui';
import { LabWorkspace } from '../../features/lab/LabWorkspace';
import { useSession } from '../../state/session';
import { C, glow, S, T, MONO } from '../../theme';

type Phase = 'meeting' | 'work' | 'report';
type Passed = Extract<SubmitResult, { passed: true }>;

const mmss = (s: number) => `${s < 0 ? '-' : ''}${Math.floor(Math.abs(s) / 60)}:${String(Math.abs(s) % 60).padStart(2, '0')}`;

/** Mission: simulated meeting with the client → real lab → server-graded delivery → report (GAME_DESIGN_2 §6). */
export default function MissionScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const { reload } = useSession();
  const [m, setM] = useState<MissionStart | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [phase, setPhase] = useState<Phase>('meeting');

  useEffect(() => {
    api
      .startMission(id)
      .then(setM)
      .catch((e) => setErr(errorText(e)));
  }, [id]);

  const close = () => (router.canGoBack() ? router.back() : router.dismissTo('/hq'));

  return (
    <View style={{ flex: 1 }}>
      <Backdrop glowY={0.0} />
      <SafeAreaView style={{ flex: 1 }}>
        <View style={styles.top}>
          <Pressable onPress={close} hitSlop={12} style={styles.close} accessibilityRole="button" accessibilityLabel="Salir de la misión">
            <Icon name="close" color={C.mist} />
          </Pressable>
          <View style={{ flex: 1 }}>
            <Text style={T.label}>{m ? `${m.mission.company.toUpperCase()} · TICKET ${m.brief.ticket}` : 'MISIÓN'}</Text>
            <Text style={T.heading}>{m?.mission.title ?? 'Preparando…'}</Text>
          </View>
        </View>
        {err && (
          <View style={{ padding: S.xl, gap: S.lg }}>
            <NovaSays expression="concerned" text={err === 'Aún no has desbloqueado esto.' ? 'Esta misión aún está bloqueada: completa primero la lección anterior.' : err} />
            <GlowButton label="Volver" variant="secondary" onPress={close} />
          </View>
        )}
        {!m && !err && (
          <View style={{ alignItems: 'center', marginTop: 80, gap: S.md }}>
            <Nova size={100} expression="thinking" materialize />
            <Text style={T.small}>Preparando el entorno del cliente en PostgreSQL…</Text>
          </View>
        )}
        {m && phase === 'meeting' && <Meeting m={m} onDone={() => setPhase('work')} />}
        {m && phase !== 'meeting' && <Work m={m} onPassed={() => (setPhase('report'), reload())} onExit={close} />}
      </SafeAreaView>
    </View>
  );
}

function Meeting({ m, onDone }: { m: MissionStart; onDone: () => void }) {
  const [shown, setShown] = useState(0);
  const [fb, setFb] = useState<Coach | null>(null);
  const [busy, setBusy] = useState(false);
  const total = m.brief.meeting.length;
  useEffect(() => {
    if (shown >= total) return;
    const t = setTimeout(() => setShown((s) => s + 1), shown === 0 ? 400 : 1300);
    return () => clearTimeout(t);
  }, [shown, total]);
  const person = m.mission.people.client;

  const choose = async (choice: string) => {
    setBusy(true);
    try {
      setFb(await api.meeting(m.attempt_id, choice));
      haptic.tap();
    } catch (e) {
      setFb({ expression: 'concerned', text: errorText(e) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.scroll}>
      <Animated.View entering={FadeInDown} style={styles.callHead}>
        <View style={[styles.avatar, glow(C.violet, 12, 0.5)]}>
          <Text style={{ color: C.ice, fontWeight: '800' }}>{person.initials}</Text>
        </View>
        <View style={{ flex: 1 }}>
          <Text style={T.heading}>{person.name}</Text>
          <Text style={T.label}>
            {person.role} · {m.mission.company}
          </Text>
        </View>
        <Chip label="● REUNIÓN" color={C.success} />
      </Animated.View>
      <View style={{ gap: S.sm, marginTop: S.lg }}>
        {m.brief.meeting.slice(0, shown).map((msg, k) => (
          <Animated.View key={k} entering={FadeInLeft.duration(320)} style={styles.msg}>
            <Text style={T.body}>{msg.text}</Text>
          </Animated.View>
        ))}
        {shown < total && (
          <Animated.View entering={FadeIn} style={[styles.msg, { alignSelf: 'flex-start', paddingVertical: 10 }]}>
            <Text style={{ color: C.mist, letterSpacing: 3 }}>•••</Text>
          </Animated.View>
        )}
      </View>
      {shown >= total && (
        <Animated.View entering={FadeInUp.delay(200)} style={{ gap: S.md, marginTop: S.xl }}>
          {!fb ? (
            <>
              <NovaSays expression="thinking" text={m.brief.decision.text} size={56} />
              {m.brief.decision.options.map((o) => (
                <Pressable key={o.id} onPress={() => choose(o.id)} disabled={busy} style={styles.opt} accessibilityRole="button" testID={`decide-${o.id}`}>
                  <Text style={T.body}>{o.label}</Text>
                </Pressable>
              ))}
            </>
          ) : (
            <>
              <NovaSays expression={fb.expression} text={fb.text} size={56} />
              <Glass style={{ gap: 6 }}>
                <Text style={[T.label, { color: C.cyan }]}>OBJETIVOS</Text>
                {m.brief.objectives.map((o) => (
                  <Text key={o} style={T.body}>
                    ▸ {o}
                  </Text>
                ))}
                <Text style={[T.label, { marginTop: 6 }]}>
                  Tiempo {mmss(m.mission.time_limit_s)} · Presupuesto {m.mission.budget} créditos · Se comprueba con 2 bases de datos ocultas
                </Text>
              </Glass>
              <GlowButton label="Abrir laboratorio" onPress={onDone} testID="open-mission-lab" />
            </>
          )}
        </Animated.View>
      )}
    </ScrollView>
  );
}

function Work({ m, onPassed, onExit }: { m: MissionStart; onPassed: () => void; onExit: () => void }) {
  const started = useRef(Date.now());
  const [now, setNow] = useState(Date.now());
  const [hints, setHints] = useState<Hint[]>([]);
  const [fails, setFails] = useState(0);
  const [coach, setCoach] = useState<Coach | null>(null);
  const [checks, setChecks] = useState<{ dataset: string; ok: boolean }[] | null>(null);
  const [result, setResult] = useState<Passed | null>(null);
  const [busy, setBusy] = useState<'hint' | 'submit' | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [showObj, setShowObj] = useState(true);

  useEffect(() => {
    if (result) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [result]);

  const left = m.mission.time_limit_s - Math.floor((now - started.current) / 1000);
  const spent = hints.reduce((a, h) => a + h.cost, 0) + fails * 50;
  const budget = m.mission.budget - spent;

  const hint = async () => {
    setBusy('hint');
    try {
      const h = await api.hint(m.attempt_id);
      setHints((hs) => [...hs, h]);
      setCoach({ expression: h.expression, text: `Pista ${h.level}/${h.of} (−${h.cost} créditos): ${h.text}` });
    } catch (e) {
      setCoach({ expression: 'concerned', text: errorText(e) === 'no_more_hints' ? 'Ya has usado todas las pistas. ¡Tú puedes!' : errorText(e) });
    } finally {
      setBusy(null);
    }
  };

  const submit = async (sql: string) => {
    if (!sql.trim()) return;
    setBusy('submit');
    try {
      const r = await api.submit(m.attempt_id, sql);
      setChecks(r.checks);
      if (r.passed) {
        haptic.ok();
        setResult(r);
        onPassed();
      } else {
        haptic.warn();
        setFails((f) => f + 1);
        setCoach(r.coach);
      }
    } catch (e) {
      setCoach({ expression: 'concerned', text: errorText(e) });
    } finally {
      setBusy(null);
    }
  };

  if (result) return <Report r={result} onExit={onExit} />;

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
      <View style={styles.hud}>
        <Hud icon="clock" label={mmss(left)} warn={left < 60} testID="timer" />
        <Hud icon="coin" label={`${budget}`} warn={budget < 400} testID="budget" />
        <Hud icon="hint" label={`${hints.length}/3`} />
      </View>
      <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
        <Pressable onPress={() => setShowObj((v) => !v)} accessibilityRole="button" accessibilityLabel="Mostrar u ocultar objetivos">
          <Glass style={{ gap: 4, marginBottom: S.md, paddingVertical: S.md }}>
            <Text style={[T.label, { color: C.cyan }]}>OBJETIVOS {showObj ? '▾' : '▸'}</Text>
            {showObj && m.brief.objectives.map((o) => <Text key={o} style={[T.small, { color: C.ice }]}>▸ {o}</Text>)}
          </Glass>
        </Pressable>
        {checks && (
          <Animated.View entering={FadeIn} style={styles.checks}>
            {checks.map((c) => (
              <Chip key={c.dataset} label={`${c.dataset === 'visible' ? 'tu base' : c.dataset} ${c.ok ? '✓' : '✗'}`} color={c.ok ? C.success : C.danger} filled />
            ))}
          </Animated.View>
        )}
        <LabWorkspace
          labId={m.lab.id}
          initialSql={'SELECT *\nFROM clientes\nLIMIT 5;'}
          coach={coach}
          onAchievement={(t) => (setToast(t), setTimeout(() => setToast(null), 3500))}
          actions={(sql) => (
            <>
              <GlowButton label="Pista" variant="secondary" small onPress={hint} loading={busy === 'hint'} disabled={hints.length >= 3} testID="hint" />
              <GlowButton label="Entregar" variant="success" small onPress={() => submit(sql)} loading={busy === 'submit'} testID="submit-mission" />
            </>
          )}
        />
        {toast && (
          <View style={{ marginTop: S.md }}>
            <AchievementToast title={toast} />
          </View>
        )}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

function Hud({ icon, label, warn, testID }: { icon: 'clock' | 'coin' | 'hint'; label: string; warn?: boolean; testID?: string }) {
  return (
    <View style={styles.hudItem} testID={testID}>
      <Icon name={icon} size={16} color={warn ? C.warning : C.cyan} />
      <Text style={[styles.hudText, warn && { color: C.warning }]}>{label}</Text>
    </View>
  );
}

function Report({ r, onExit }: { r: Passed; onExit: () => void }) {
  const router = useRouter();
  const { profile } = useSession();
  const compName = (k: string) => profile?.competencies.find((c) => c.id === k)?.name ?? k;
  const gradeColor = r.grade.startsWith('A') ? C.success : r.grade === 'B' ? C.cyan : C.warning;
  return (
    <ScrollView contentContainerStyle={[styles.scroll, { gap: S.lg }]}>
      <XpBurst xp={r.xp} title="Misión cumplida" />
      <Animated.View entering={FadeInDown.delay(300)} style={{ flexDirection: 'row', gap: S.md }}>
        <Glass style={[styles.gradeBox, { borderColor: gradeColor }]} testID="grade">
          <Text style={[styles.grade, { color: gradeColor }]}>{r.grade}</Text>
          <Text style={T.label}>Nota · {r.score}/100</Text>
        </Glass>
        <Glass style={{ flex: 1, gap: 6, justifyContent: 'center' }}>
          <Text style={T.small}>⏱ {mmss(r.elapsed_s)} de {mmss(r.time_limit_s)}</Text>
          <Text style={T.small}>
            ◎ {r.budget - r.spent} de {r.budget} créditos
          </Text>
          <Text style={T.small}>✓ {r.checks.filter((c) => c.ok).length}/{r.checks.length} bases de datos</Text>
        </Glass>
      </Animated.View>
      <Animated.View entering={FadeInDown.delay(450)}>
        <Glass style={{ gap: S.sm }}>
          <Text style={[T.label, { color: C.cyan }]}>CÓMO TRABAJASTE</Text>
          {r.procedure.map((p) => (
            <View key={p.label} style={{ flexDirection: 'row', gap: S.sm, alignItems: 'center' }}>
              <Icon name={p.ok ? 'check' : 'close'} size={18} color={p.ok ? C.success : C.dim} />
              <Text style={[T.small, { color: p.ok ? C.ice : C.mist, flex: 1 }]}>{p.label}</Text>
            </View>
          ))}
        </Glass>
      </Animated.View>
      <Animated.View entering={FadeInDown.delay(600)}>
        <Glass style={{ gap: S.md }}>
          <Text style={[T.label, { color: C.cyan }]}>DOMINIO (meta {Math.round(r.threshold * 100)} %)</Text>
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
      <NovaSays expression="celebrate" text={r.coach.text} />
      <GlowButton label="Volver al HQ" onPress={() => router.dismissTo('/hq')} testID="back-hq" />
      <GlowButton label="Ver mapa" variant="secondary" onPress={() => router.dismissTo('/map')} />
      <GlowButton label="Cerrar" variant="ghost" onPress={onExit} />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  top: { flexDirection: 'row', alignItems: 'center', gap: S.sm, paddingHorizontal: S.lg, paddingVertical: S.sm, borderBottomWidth: 1, borderBottomColor: C.edge },
  close: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  scroll: { padding: S.xl, paddingBottom: 80 },
  callHead: { flexDirection: 'row', alignItems: 'center', gap: S.md },
  avatar: { width: 52, height: 52, borderRadius: 26, backgroundColor: 'rgba(169,139,255,0.25)', borderWidth: 1.5, borderColor: C.violet, alignItems: 'center', justifyContent: 'center' },
  msg: { maxWidth: '88%', padding: S.md, borderRadius: 16, borderTopLeftRadius: 4, backgroundColor: 'rgba(169,139,255,0.12)', borderWidth: 1, borderColor: 'rgba(169,139,255,0.3)' },
  opt: { minHeight: 54, padding: S.md, borderRadius: 14, borderWidth: 1, borderColor: C.edgeStrong, backgroundColor: 'rgba(47,123,255,0.08)', justifyContent: 'center' },
  hud: { flexDirection: 'row', justifyContent: 'space-around', paddingVertical: S.sm, borderBottomWidth: 1, borderBottomColor: C.edge, backgroundColor: 'rgba(7,18,38,0.7)' },
  hudItem: { flexDirection: 'row', alignItems: 'center', gap: 6, minHeight: 28 },
  hudText: { color: C.ice, fontFamily: MONO, fontWeight: '700', fontSize: 15 },
  checks: { flexDirection: 'row', gap: S.sm, marginBottom: S.md, flexWrap: 'wrap' },
  gradeBox: { width: 120, alignItems: 'center', justifyContent: 'center', borderWidth: 2 },
  grade: { fontSize: 52, fontWeight: '900' },
});
