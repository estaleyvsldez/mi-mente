import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, FadeInDown } from 'react-native-reanimated';

import { api, engineName, errorText } from '../../api/client';
import type { Coach, ExecResult, TableInfo } from '../../api/types';
import { DataTable } from '../../components/DataTable';
import { Chip, Glass, GlowButton, haptic, NovaSays } from '../../components/ui';
import { C, S, T, MONO } from '../../theme';
import { SqlEditor } from './SqlEditor';

type Tab = 'editor' | 'explorer' | 'log';
type LogEntry = { sql: string; ok: boolean; ms: number; status: string; at: number };

type Props = {
  labId: string;
  initialSql?: string;
  /** Extra actions shown next to "Ejecutar" (e.g. Entregar in a mission). Receives the current SQL. */
  actions?: (sql: string) => ReactNode;
  onSqlChange?: (sql: string) => void;
  onAchievement?: (title: string) => void;
  coach?: Coach | null;
};

/**
 * The lab: editor + programmer keys, real PostgreSQL results, schema explorer and a session log. Everything shown here
 * comes back from the player's isolated database (services/api/app/labs.py) — nothing is simulated on the device.
 */
export function LabWorkspace({ labId, initialSql = '', actions, onSqlChange, onAchievement, coach }: Props) {
  const [tab, setTab] = useState<Tab>('editor');
  const [sql, setSql] = useState(initialSql);
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<ExecResult | null>(null);
  const [netErr, setNetErr] = useState<string | null>(null);
  const [tables, setTables] = useState<TableInfo[]>([]);
  const [log, setLog] = useState<LogEntry[]>([]);
  const [open, setOpen] = useState<string | null>('clientes');

  const loadSchema = useCallback(() => api.schema(labId).then((s) => setTables(s.tables)).catch(() => {}), [labId]);
  useEffect(() => {
    loadSchema();
  }, [loadSchema]);

  const change = (v: string) => {
    setSql(v);
    onSqlChange?.(v);
  };

  const run = async () => {
    if (!sql.trim()) return;
    setBusy(true);
    setNetErr(null);
    try {
      const r = await api.execute(labId, sql);
      setRes(r);
      if (r.ok) haptic.ok();
      else haptic.warn();
      if (r.achievement) onAchievement?.(r.achievement.title);
      const status = r.ok ? (r.result ? `${r.result.rows.length} filas` : r.status ?? 'OK') : r.error?.sqlstate ?? 'error';
      setLog((l) => [{ sql, ok: r.ok, ms: r.duration_ms, status, at: Date.now() }, ...l].slice(0, 30));
      if (r.ok && /\b(create|drop|alter|insert|delete|update)\b/i.test(sql)) loadSchema();
    } catch (e) {
      setNetErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const reset = async () => {
    setBusy(true);
    try {
      await api.resetLab(labId);
      setRes(null);
      setLog((l) => [{ sql: '— base de datos restaurada a su estado inicial —', ok: true, ms: 0, status: 'reset', at: Date.now() }, ...l]);
      await loadSchema();
    } catch (e) {
      setNetErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const idents = tables.flatMap((t) => [t.name, ...t.columns.map((c) => c.name)]).filter((v, i, a) => a.indexOf(v) === i);

  return (
    <View style={{ gap: S.md }}>
      <View style={styles.tabs} accessibilityRole="tablist">
        {(
          [
            ['editor', 'Editor'],
            ['explorer', 'Explorador'],
            ['log', `Registro${log.length ? ` · ${log.length}` : ''}`],
          ] as [Tab, string][]
        ).map(([k, label]) => (
          <Pressable
            key={k}
            onPress={() => setTab(k)}
            accessibilityRole="tab"
            accessibilityState={{ selected: tab === k }}
            testID={`labtab-${k}`}
            style={[styles.tab, tab === k && styles.tabOn]}
          >
            <Text style={[styles.tabText, tab === k && { color: C.void }]}>{label}</Text>
          </Pressable>
        ))}
      </View>

      {tab === 'editor' && (
        <Animated.View entering={FadeIn.duration(180)} style={{ gap: S.md }}>
          <SqlEditor value={sql} onChange={change} identifiers={idents} testID="sql-input" />
          <View style={styles.actions}>
            <GlowButton label="Ejecutar" onPress={run} loading={busy} style={{ flex: 1 }} testID="run" />
            {actions?.(sql)}
          </View>
          {netErr && <Text style={[T.small, { color: C.danger }]}>{netErr}</Text>}
          {coach && <NovaSays text={coach.text} expression={coach.expression} size={56} />}
          {res && <ResultPanel res={res} />}
        </Animated.View>
      )}

      {tab === 'explorer' && (
        <Animated.View entering={FadeIn.duration(180)} style={{ gap: S.sm }}>
          <Text style={T.small}>Base de datos aislada solo para ti · {engineName()}. Toca un nombre para añadirlo al editor.</Text>
          {tables.map((t) => (
            <Glass key={t.name} style={{ padding: S.md }}>
              <Pressable onPress={() => setOpen(open === t.name ? null : t.name)} style={styles.tableHead} accessibilityRole="button" testID={`table-${t.name}`}>
                <Text style={[T.heading, { fontFamily: MONO, fontSize: 16 }]}>▦ {t.name}</Text>
                <Chip label={`${t.rows} filas`} />
              </Pressable>
              {open === t.name &&
                t.columns.map((c) => (
                  <Pressable
                    key={c.name}
                    onPress={() => {
                      change(sql + (sql && !/\s$/.test(sql) ? ' ' : '') + c.name);
                      setTab('editor');
                    }}
                    style={styles.colRow}
                    accessibilityRole="button"
                    accessibilityLabel={`Columna ${c.name}, tipo ${c.type}`}
                  >
                    <Text style={[T.mono, { flex: 1 }]}>
                      {c.pk ? '🔑 ' : '   '}
                      {c.name}
                    </Text>
                    <Text style={[T.label, { fontFamily: MONO }]}>
                      {c.type}
                      {c.not_null ? ' · NOT NULL' : ''}
                    </Text>
                  </Pressable>
                ))}
            </Glass>
          ))}
          <GlowButton label="Restaurar base de datos" variant="secondary" small onPress={reset} loading={busy} testID="reset" />
        </Animated.View>
      )}

      {tab === 'log' && (
        <Animated.View entering={FadeIn.duration(180)} style={{ gap: 6 }}>
          {log.length === 0 && <Text style={T.small}>Aún no has ejecutado nada en esta sesión.</Text>}
          {log.map((l) => (
            <Pressable key={l.at} onPress={() => (l.status !== 'reset' ? (change(l.sql), setTab('editor')) : null)} style={styles.logRow}>
              <Text style={[styles.logDot, { color: l.ok ? C.success : C.danger }]}>●</Text>
              <View style={{ flex: 1 }}>
                <Text style={[T.mono, { fontSize: 12.5 }]} numberOfLines={2}>
                  {l.sql}
                </Text>
                <Text style={T.label}>
                  {new Date(l.at).toLocaleTimeString()} · {l.status} · {l.ms} ms
                </Text>
              </View>
            </Pressable>
          ))}
        </Animated.View>
      )}
    </View>
  );
}

export function ResultPanel({ res }: { res: ExecResult }) {
  if (!res.ok && res.error) {
    return (
      <Animated.View entering={FadeInDown.duration(220)} style={styles.errBox} testID="exec-error">
        <Text style={styles.errTitle}>
          ERROR {res.error.sqlstate ? `· ${res.error.sqlstate}` : ''}
        </Text>
        <Text style={[T.mono, { color: '#FFD3DC' }]}>{res.error.message}</Text>
        {res.error.hint ? <Text style={[T.small, { marginTop: 4 }]}>HINT: {res.error.hint}</Text> : null}
        {res.coach && (
          <View style={{ marginTop: S.md }}>
            <NovaSays text={res.coach.text} expression={res.coach.expression} size={52} />
          </View>
        )}
      </Animated.View>
    );
  }
  const r = res.result;
  return (
    <Animated.View entering={FadeInDown.duration(220)} style={{ gap: S.sm }} testID="exec-ok">
      <View style={styles.meta}>
        <Chip label={res.engine ?? engineName()} color={C.electric} filled />
        <Text style={T.label}>
          {r ? `${r.rows.length} fila${r.rows.length === 1 ? '' : 's'}` : res.status ?? 'OK'} · {res.duration_ms} ms
          {res.statements && res.statements > 1 ? ` · ${res.statements} sentencias` : ''}
        </Text>
      </View>
      {r ? <DataTable columns={r.columns.map((c) => c.name)} rows={r.rows} /> : <Text style={T.small}>Sentencia ejecutada: {res.status ?? 'OK'}{res.rowcount != null && res.rowcount >= 0 ? ` (${res.rowcount} filas afectadas)` : ''}.</Text>}
      {r?.truncated && <Text style={[T.label, { color: C.warning }]}>Resultado recortado a 500 filas / 1 MB para proteger el laboratorio.</Text>}
      {res.notices?.map((n, i) => (
        <Text key={i} style={[T.label, { fontFamily: MONO }]}>
          NOTICE: {n}
        </Text>
      ))}
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  tabs: { flexDirection: 'row', backgroundColor: 'rgba(11,27,54,0.8)', borderRadius: 12, padding: 4, gap: 4, borderWidth: 1, borderColor: C.edge },
  tab: { flex: 1, minHeight: 38, borderRadius: 9, alignItems: 'center', justifyContent: 'center' },
  tabOn: { backgroundColor: C.cyan },
  tabText: { color: C.mist, fontWeight: '700', fontSize: 13.5 },
  actions: { flexDirection: 'row', gap: S.sm, alignItems: 'center' },
  tableHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', minHeight: 36 },
  colRow: { flexDirection: 'row', alignItems: 'center', minHeight: 40, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.edge },
  logRow: { flexDirection: 'row', gap: S.sm, padding: S.sm, borderRadius: 10, backgroundColor: 'rgba(11,27,54,0.6)' },
  logDot: { fontSize: 10, marginTop: 4 },
  errBox: { borderWidth: 1, borderColor: 'rgba(255,92,122,0.5)', backgroundColor: 'rgba(255,92,122,0.08)', borderRadius: 12, padding: S.md },
  errTitle: { color: C.danger, fontWeight: '800', fontSize: 12, letterSpacing: 1, marginBottom: 4 },
  meta: { flexDirection: 'row', alignItems: 'center', gap: S.sm },
});
