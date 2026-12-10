import { useEffect, useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, FadeInDown } from 'react-native-reanimated';

import { api, engineName, errorText } from '../../api/client';
import type { CheckResult, ResultSet, Step } from '../../api/types';
import { DataTable, type Mark } from '../../components/DataTable';
import { Chip, GlowButton, haptic } from '../../components/ui';
import { C, S, T, MONO } from '../../theme';

type BuilderStep = Extract<Step, { type: 'builder' }>;

/**
 * Tap-to-build query: choose columns and a WHERE value, see the SQL being written, run it on the player's real
 * PostgreSQL lab and watch a conceptual sequential scan over the real rows before the real result appears.
 */
export function QueryBuilder({ lessonId, step, labId, onChecked }: { lessonId: string; step: BuilderStep; labId: string; onChecked: (r: CheckResult) => void }) {
  const [cols, setCols] = useState<string[]>([]);
  const [value, setValue] = useState<string | null>(null);
  const [base, setBase] = useState<ResultSet | null>(null);
  const [scanAt, setScanAt] = useState(-1);
  const [result, setResult] = useState<ResultSet | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  useEffect(() => () => void (timer.current && clearInterval(timer.current)), []);

  const toggle = (c: string) => {
    haptic.tap();
    setCols((cs) => (cs.includes(c) ? cs.filter((x) => x !== c) : [...cs, c]));
  };
  const sql = `SELECT ${cols.length ? cols.join(', ') : '…'}\nFROM ${step.table}${value ? `\nWHERE ${step.filter_column} = '${value}'` : ''};`;
  const ready = cols.length > 0 && value != null;

  const run = async () => {
    setBusy(true);
    setErr(null);
    setResult(null);
    try {
      // Real data for the scan: the rows the engine will visit, straight from the player's lab.
      const scan = await api.execute(labId, `SELECT id, ${step.filter_column} FROM ${step.table} ORDER BY id`);
      const real = await api.execute(labId, sql);
      if (!scan.ok || !scan.result || !real.ok || !real.result) throw new Error(real.error?.message ?? 'error');
      setBase(scan.result);
      let i = 0;
      timer.current && clearInterval(timer.current);
      const total = scan.result.rows.length;
      const stepMs = Math.max(18, Math.min(60, 1800 / total));
      timer.current = setInterval(() => {
        i += 1;
        setScanAt(i);
        if (i >= total) {
          clearInterval(timer.current!);
          setResult(real.result!);
          api.check(lessonId, step.id, { columns: cols, value }).then(onChecked).catch((e) => setErr(errorText(e)));
        }
      }, stepMs);
    } catch (e) {
      setErr(e instanceof Error && !(e as { status?: number }).status ? e.message : errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const marks: Record<number, Mark> = {};
  base?.rows.forEach((r, i) => {
    if (i < scanAt) marks[i] = r[1] === value ? 'hit' : 'miss';
    else if (i === scanAt) marks[i] = 'scan';
  });

  return (
    <View style={{ gap: S.md }}>
      <Text style={T.label}>1 · ¿Qué columnas quieres ver? (SELECT)</Text>
      <View style={styles.wrap}>
        {step.columns.map((c) => (
          <Pressable key={c} onPress={() => toggle(c)} style={[styles.tok, cols.includes(c) && styles.tokOn]} accessibilityRole="checkbox" accessibilityState={{ checked: cols.includes(c) }} testID={`b-col-${c}`}>
            <Text style={[styles.tokText, cols.includes(c) && { color: C.void }]}>{c}</Text>
          </Pressable>
        ))}
      </View>
      <Text style={T.label}>2 · ¿Qué condición? (WHERE {step.filter_column} = …)</Text>
      <View style={styles.wrap}>
        {step.filter_values.map((v) => (
          <Pressable key={v} onPress={() => (haptic.tap(), setValue(v))} style={[styles.tok, value === v && styles.tokOn]} accessibilityRole="radio" accessibilityState={{ selected: value === v }} testID={`b-val-${v}`}>
            <Text style={[styles.tokText, value === v && { color: C.void }]}>{v}</Text>
          </Pressable>
        ))}
      </View>
      <Animated.View entering={FadeIn} style={styles.code}>
        <Text style={[T.mono, { lineHeight: 21 }]} testID="builder-sql">
          {sql}
        </Text>
      </Animated.View>
      <GlowButton label={`Ejecutar en ${engineName()}`} onPress={run} disabled={!ready} loading={busy} testID="builder-run" />
      {err && <Text style={{ color: C.danger }}>{err}</Text>}
      {base && (
        <Animated.View entering={FadeInDown} style={{ gap: 6 }}>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
            <Chip label="VISUALIZACIÓN CONCEPTUAL" color={C.warning} />
            <Text style={T.label}>
              fila {Math.min(scanAt + 1, base.rows.length)} / {base.rows.length}
            </Text>
          </View>
          <Text style={T.label}>Así recorre el motor la tabla (un «seq scan»): mira cada fila y se queda con las que cumplen la condición. Las filas son las reales de tu laboratorio.</Text>
          <ScrollView style={{ maxHeight: 220 }} nestedScrollEnabled>
            <DataTable columns={base.columns.map((c) => c.name)} rows={base.rows} rowMarks={marks} animate={false} maxRows={80} />
          </ScrollView>
        </Animated.View>
      )}
      {result && (
        <Animated.View entering={FadeInDown} style={{ gap: 6 }}>
          <Chip label={`RESULTADO REAL · ${result.rows.length} filas`} color={C.success} filled />
          <DataTable columns={result.columns.map((c) => c.name)} rows={result.rows} />
        </Animated.View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  tok: { minHeight: 40, paddingHorizontal: 14, borderRadius: 10, borderWidth: 1, borderColor: C.edgeStrong, justifyContent: 'center', backgroundColor: 'rgba(47,123,255,0.1)' },
  tokOn: { backgroundColor: C.cyan, borderColor: C.cyan },
  tokText: { color: C.ice, fontFamily: MONO, fontWeight: '700', fontSize: 14 },
  code: { padding: S.md, borderRadius: 12, backgroundColor: 'rgba(3,6,13,0.8)', borderWidth: 1, borderColor: C.edge },
});
