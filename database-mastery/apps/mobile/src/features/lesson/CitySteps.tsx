import { useEffect, useMemo, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, FadeInDown, ZoomIn } from 'react-native-reanimated';

import { api, engineName, errorText } from '../../api/client';
import type { ExecResult, ResultSet, Step } from '../../api/types';
import { DataTable } from '../../components/DataTable';
import { Glass, GlowButton, haptic } from '../../components/ui';
import { ResultPanel } from '../lab/LabWorkspace';
import { C, S, T } from '../../theme';

type Experiment = Extract<Step, { type: 'experiment' }>;
type Group = Extract<Step, { type: 'group' }>;
type Link = Extract<Step, { type: 'link' }>;

/**
 * "Experiment" step: the player runs each prepared query on their own lab and compares what the real engine returns
 * (rows, counts, or errors). NOVA's explanation for a variant only appears after its real result. The step is done
 * once every variant has been tried.
 */
export function ExperimentStep({ step, lab, onDone }: { step: Experiment; lab: string; onDone: () => void }) {
  const [active, setActive] = useState<string | null>(null);
  const [results, setResults] = useState<Record<string, ExecResult>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const done = useRef(false);

  const run = async (id: string, sql: string) => {
    haptic.tap();
    setActive(id);
    if (results[id]) return;
    setBusy(id);
    try {
      const r = await api.execute(lab, sql);
      setResults((m) => ({ ...m, [id]: r }));
    } catch (e) {
      setResults((m) => ({ ...m, [id]: { ok: false, duration_ms: 0, error: { sqlstate: null, message: errorText(e) } } }));
    } finally {
      setBusy(null);
    }
  };
  useEffect(() => {
    if (!done.current && step.variants.every((v) => results[v.id])) {
      done.current = true;
      onDone();
    }
  }, [results, step.variants, onDone]);

  const v = step.variants.find((x) => x.id === active);
  const res = active ? results[active] : undefined;
  return (
    <View style={{ gap: S.md }}>
      <View style={styles.chips}>
        {step.variants.map((x) => (
          <Pressable
            key={x.id}
            onPress={() => run(x.id, x.sql)}
            accessibilityRole="button"
            accessibilityState={{ selected: active === x.id }}
            testID={`exp-${x.id}`}
            style={[styles.chip, active === x.id && styles.chipOn, results[x.id] && active !== x.id && styles.chipDone]}
          >
            <Text style={[styles.chipText, active === x.id && { color: C.void }]}>
              {results[x.id] ? '✓ ' : '▶ '}
              {x.label}
            </Text>
          </Pressable>
        ))}
      </View>
      {v && (
        <Animated.View key={v.id} entering={FadeIn.duration(200)} style={{ gap: S.sm }}>
          <View style={styles.code}>
            <Text style={[T.mono, { fontSize: 12.5 }]}>{v.sql}</Text>
          </View>
          {busy === v.id && <Text style={T.small}>Ejecutando en {engineName()}…</Text>}
          {res && <ResultPanel res={res} />}
          {res && (
            <Animated.View entering={FadeInDown.delay(150)}>
              <Glass accent={res.ok ? C.cyan : C.warning}>
                <Text style={T.body}>{v.explain}</Text>
              </Glass>
            </Animated.View>
          )}
        </Animated.View>
      )}
      {!v && <Text style={T.small}>Toca cada consulta para ejecutarla en tu base de datos.</Text>}
    </View>
  );
}

/**
 * "Group" step: the player's real rows drop one by one into a bucket per group (a visual model of GROUP BY), then the
 * real engine computes the GROUP BY result. The animation only replays real rows; the numbers that count are the
 * engine's, shown last.
 */
export function GroupStep({ step, lab, onDone }: { step: Group; lab: string; onDone: () => void }) {
  const [rows, setRows] = useState<unknown[][] | null>(null);
  const [n, setN] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [real, setReal] = useState<ResultSet | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api
      .execute(lab, step.sql)
      .then((r) => (r.ok && r.result ? setRows(r.result.rows) : setErr(r.error?.message ?? 'error')))
      .catch((e) => setErr(errorText(e)));
  }, [lab, step.sql]);
  useEffect(() => {
    if (!playing || !rows) return;
    if (n >= rows.length) return setPlaying(false);
    const id = setTimeout(() => setN((v) => v + 1), rows.length > 40 ? 70 : 110);
    return () => clearTimeout(id);
  }, [playing, n, rows]);

  const keys = useMemo(() => [...new Set((rows ?? []).map((r) => String(r[0])))].sort(), [rows]);
  const counts = useMemo(() => {
    const m: Record<string, number> = {};
    (rows ?? []).slice(0, n).forEach((r) => (m[String(r[0])] = (m[String(r[0])] ?? 0) + 1));
    return m;
  }, [rows, n]);
  const current = rows && n > 0 && n <= rows.length ? rows[n - 1] : null;
  const finished = !!rows && n >= rows.length;

  const showReal = async () => {
    try {
      const r = await api.execute(lab, step.result_sql);
      if (r.ok && r.result) {
        setReal(r.result);
        haptic.ok();
        onDone();
      } else setErr(r.error?.message ?? 'error');
    } catch (e) {
      setErr(errorText(e));
    }
  };

  if (err) return <Text style={{ color: C.danger }}>{err}</Text>;
  if (!rows) return <Text style={T.small}>Leyendo tus filas reales…</Text>;
  const palette = [C.electric, C.violet, C.success, C.warning, C.cyan, C.danger];
  return (
    <View style={{ gap: S.md }}>
      <View style={styles.feed}>
        <Text style={T.label}>
          Fila {Math.min(n, rows.length)} de {rows.length}
        </Text>
        {current ? (
          <Animated.Text key={n} entering={ZoomIn.duration(120)} style={[T.mono, { color: C.ice }]}>
            {String(current[0])} · {String(current[1])} € → grupo {String(current[0])}
          </Animated.Text>
        ) : (
          <Text style={T.small}>{finished ? 'Todas las filas agrupadas.' : 'Pulsa «Agrupar» para empezar.'}</Text>
        )}
      </View>
      <View style={styles.buckets}>
        {keys.map((k, i) => (
          <View key={k} style={[styles.bucket, { borderColor: palette[i % palette.length] }, current && String(current[0]) === k && { backgroundColor: palette[i % palette.length] + '33' }]}>
            <Text style={[T.label, { color: C.ice }]} numberOfLines={1}>
              {k}
            </Text>
            <Text style={[T.mono, { fontSize: 20, fontWeight: '800' }]}>{counts[k] ?? 0}</Text>
          </View>
        ))}
      </View>
      {!finished && <GlowButton label={playing ? 'Agrupando…' : 'Agrupar'} onPress={() => (haptic.tap(), setPlaying(true))} disabled={playing} testID="group-play" />}
      {finished && !real && <GlowButton label={`Calcularlo de verdad con GROUP BY`} onPress={showReal} testID="group-real" />}
      {real && (
        <Animated.View entering={FadeInDown} style={{ gap: 6 }}>
          <View style={styles.code}>
            <Text style={[T.mono, { fontSize: 12.5 }]}>{step.result_sql}</Text>
          </View>
          <DataTable columns={real.columns.map((c) => c.name)} rows={real.rows} />
          <Text style={T.label}>Resultado calculado por {engineName()} con tus datos reales</Text>
        </Animated.View>
      )}
    </View>
  );
}

/**
 * "Link" step: tap a column of the left table, then the column of the right table it points to. The pair is checked by
 * the server; when correct, the connection is drawn.
 */
export function LinkStep({ step, solved, onPick }: { step: Link; solved: boolean; onPick: (answer: string) => Promise<boolean> }) {
  const [left, setLeft] = useState<string | null>(null);
  const [right, setRight] = useState<string | null>(null);
  const [wrong, setWrong] = useState(false);
  const pickRight = async (c: string) => {
    if (!left || solved) return;
    haptic.tap();
    setRight(c);
    const ok = await onPick(`${left}->${c}`);
    setWrong(!ok);
    if (!ok) setTimeout(() => (setLeft(null), setRight(null), setWrong(false)), 900);
  };
  const Col = ({ side, c }: { side: 'l' | 'r'; c: string }) => {
    const on = side === 'l' ? left === c : right === c;
    return (
      <Pressable
        onPress={() => (side === 'l' ? (haptic.tap(), !solved && (setLeft(c), setRight(null))) : pickRight(c))}
        disabled={solved || (side === 'r' && !left)}
        accessibilityRole="button"
        testID={`link-${side}-${c}`}
        style={[styles.col, on && { borderColor: wrong ? C.danger : C.cyan, backgroundColor: (wrong ? C.danger : C.cyan) + '26' }]}
      >
        <Text style={[T.mono, { fontSize: 13.5 }]}>{c}</Text>
      </Pressable>
    );
  };
  return (
    <View style={{ gap: S.md }}>
      <Table name={step.left.table} hint={!left ? '1 · toca una columna' : undefined}>
        {step.left.columns.map((c) => (
          <Col key={c} side="l" c={c} />
        ))}
      </Table>
      <View style={{ alignItems: 'center', minHeight: 40, justifyContent: 'center' }}>
        {solved ? (
          <Animated.View entering={ZoomIn} style={styles.linkCard}>
            <Text style={[T.mono, { color: C.cyan, fontWeight: '800' }]}>
              {step.left.table}.{left} ──▶ {step.right.table}.{right}
            </Text>
            <Text style={T.label}>FOREIGN KEY</Text>
          </Animated.View>
        ) : (
          <Text style={[T.mono, { color: left ? C.cyan : C.dim, fontSize: 20 }]}>{left ? '▼' : '·'}</Text>
        )}
      </View>
      <Table name={step.right.table} hint={left && !solved ? '2 · ¿a qué columna apunta?' : undefined}>
        {step.right.columns.map((c) => (
          <Col key={c} side="r" c={c} />
        ))}
      </Table>
    </View>
  );
}

function Table({ name, hint, children }: { name: string; hint?: string; children: React.ReactNode }) {
  return (
    <View style={styles.table}>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
        <Text style={[T.label, { color: C.cyan }]}>TABLA {name}</Text>
        {hint && <Text style={[T.label, { color: C.warning }]}>{hint}</Text>}
      </View>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>{children}</View>
    </View>
  );
}

const styles = StyleSheet.create({
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: S.sm },
  chip: { minHeight: 44, paddingHorizontal: S.lg, borderRadius: 22, borderWidth: 1, borderColor: C.edgeStrong, justifyContent: 'center', backgroundColor: 'rgba(47,123,255,0.1)' },
  chipOn: { backgroundColor: C.cyan, borderColor: C.cyan },
  chipDone: { borderColor: C.success },
  chipText: { color: C.ice, fontWeight: '700', fontSize: 14 },
  code: { padding: S.md, borderRadius: 10, backgroundColor: 'rgba(3,6,13,0.7)', borderWidth: 1, borderColor: C.edge },
  feed: { gap: 4, padding: S.md, borderRadius: 12, borderWidth: 1, borderColor: C.edge, minHeight: 64 },
  buckets: { flexDirection: 'row', flexWrap: 'wrap', gap: S.sm },
  bucket: { width: '31%', flexGrow: 1, alignItems: 'center', gap: 2, paddingVertical: S.md, borderRadius: 12, borderWidth: 1.5 },
  table: { gap: S.sm, padding: S.md, borderRadius: 14, borderWidth: 1, borderColor: C.edge, backgroundColor: 'rgba(3,6,13,0.45)' },
  col: { minHeight: 44, paddingHorizontal: S.md, borderRadius: 10, borderWidth: 1, borderColor: C.edgeStrong, justifyContent: 'center' },
  linkCard: { alignItems: 'center', gap: 2, paddingHorizontal: S.lg, paddingVertical: S.sm, borderRadius: 12, borderWidth: 1, borderColor: C.cyan, backgroundColor: 'rgba(63,224,255,0.1)' },
});

