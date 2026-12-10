import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, FadeInDown, FadeInLeft, FadeInUp, ZoomIn } from 'react-native-reanimated';
import Svg, { Circle, ClipPath, Defs } from 'react-native-svg';

import { C, S, T, MONO } from '../../theme';

/**
 * Concept animations for SQL City lessons 2-5. Like the lesson 1 visuals they explain ideas with made-up miniature
 * examples; real data always comes from the player's lab in the next steps.
 */
export type CityVisualKind = 'filters' | 'precedence' | 'null' | 'funnel' | 'having' | 'tables' | 'alias' | 'dml' | 'tx';

export function CityVisual({ kind }: { kind: CityVisualKind }) {
  switch (kind) {
    case 'filters':
      return <Venn />;
    case 'precedence':
      return <Precedence />;
    case 'null':
      return <NullCards />;
    case 'funnel':
      return <Funnel />;
    case 'having':
      return <Having />;
    case 'tables':
      return <ForeignKey />;
    case 'alias':
      return <Alias />;
    case 'dml':
      return <Dml />;
    case 'tx':
      return <Transaction />;
  }
}

/** Cycles 0..n-1 every `ms`: drives the looping explanations. */
function useTick(n: number, ms: number) {
  const [k, setK] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setK((v) => (v + 1) % n), ms);
    return () => clearInterval(id);
  }, [n, ms]);
  return k;
}

function Venn() {
  const mode = useTick(2, 1800) === 0 ? 'AND' : 'OR';
  const fill = 'rgba(63,224,255,0.55)';
  return (
    <View style={[styles.box, { alignItems: 'center' }]}>
      <Svg width={240} height={130} viewBox="0 0 240 130">
        <Defs>
          <ClipPath id="clipA">
            <Circle cx={92} cy={65} r={54} />
          </ClipPath>
        </Defs>
        {mode === 'OR' && <Circle cx={92} cy={65} r={54} fill={fill} />}
        {mode === 'OR' && <Circle cx={148} cy={65} r={54} fill={fill} />}
        {mode === 'AND' && <Circle cx={148} cy={65} r={54} fill={fill} clipPath="url(#clipA)" />}
        <Circle cx={92} cy={65} r={54} stroke={C.electric} strokeWidth={2} fill="none" />
        <Circle cx={148} cy={65} r={54} stroke={C.violet} strokeWidth={2} fill="none" />
      </Svg>
      <View style={styles.rowBetween}>
        <Text style={[T.mono, { color: C.electric, fontSize: 12 }]}>ciudad = 'Madrid'</Text>
        <Text style={[T.mono, { color: C.violet, fontSize: 12 }]}>gasto &gt; 500</Text>
      </View>
      <Animated.Text key={mode} entering={ZoomIn.duration(250)} style={[T.title, { color: C.cyan, marginTop: 4 }]}>
        {mode}
      </Animated.Text>
      <Text style={T.label}>{mode === 'AND' ? 'solo la zona común: se cumplen las dos' : 'todo lo coloreado: basta con una'}</Text>
    </View>
  );
}

function Precedence() {
  const k = useTick(3, 1700);
  const lines = [
    { text: "ciudad = 'Bilbao' OR ciudad = 'Málaga' AND gasto >= 1000", note: 'Lo que escribes' },
    { text: "ciudad = 'Bilbao' OR (ciudad = 'Málaga' AND gasto >= 1000)", note: 'Lo que entiende el motor: AND primero' },
    { text: "(ciudad = 'Bilbao' OR ciudad = 'Málaga') AND gasto >= 1000", note: 'Lo que querías: con paréntesis' },
  ];
  return (
    <View style={[styles.box, { gap: 8 }]}>
      {lines.map((l, i) => (
        <View key={i} style={[styles.part, k === i && { borderColor: i === 1 ? C.warning : C.cyan, backgroundColor: (i === 1 ? C.warning : C.cyan) + '18' }]}>
          <Text style={[T.label, { color: k === i ? C.ice : C.mist }]}>{l.note}</Text>
          <Text style={[T.mono, { fontSize: 12.5 }]}>{l.text}</Text>
        </View>
      ))}
    </View>
  );
}

function NullCards() {
  const cards = [
    { v: '0', say: 'un número: cero', color: C.electric },
    { v: "''", say: 'un texto vacío', color: C.violet },
    { v: 'NULL', say: 'no lo sabemos', color: C.warning },
  ];
  return (
    <View style={[styles.box, { flexDirection: 'row', gap: S.sm }]}>
      {cards.map((c, i) => (
        <Animated.View key={c.v} entering={FadeInUp.delay(200 + i * 350)} style={[styles.nullCard, { borderColor: c.color }]}>
          <Text style={[T.mono, { color: c.color, fontSize: 20, fontWeight: '800' }]}>{c.v}</Text>
          <Text style={[T.label, { textAlign: 'center' }]}>{c.say}</Text>
        </Animated.View>
      ))}
    </View>
  );
}

function Funnel() {
  const k = useTick(14, 260);
  const n = Math.min(k, 10);
  return (
    <View style={[styles.box, { alignItems: 'center', gap: S.md }]}>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, justifyContent: 'center', width: 220 }}>
        {Array.from({ length: 10 }, (_, i) => (
          <View key={i} style={[styles.dot, i < n && { opacity: 0.15 }]} />
        ))}
      </View>
      <Text style={[T.label, { color: C.cyan }]}>▼ 10 filas</Text>
      <View style={styles.result}>
        <Text style={[T.mono, { fontSize: 16 }]}>count(*) = </Text>
        <Text style={[T.mono, { fontSize: 22, color: C.cyan, fontWeight: '800' }]}>{n}</Text>
      </View>
      <Text style={T.label}>muchas filas entran, un solo valor sale</Text>
    </View>
  );
}

function Having() {
  const stage = useTick(3, 1900);
  const groups = [
    { c: 'Madrid', n: 9 },
    { c: 'Bilbao', n: 6 },
    { c: 'Sevilla', n: 11 },
  ];
  return (
    <View style={[styles.box, { gap: 10 }]}>
      <View style={styles.rowBetween}>
        {['filas', 'GROUP BY', 'HAVING count(*) > 8'].map((s, i) => (
          <Text key={s} style={[T.mono, { fontSize: 11.5, color: stage === i ? C.cyan : C.mist, fontWeight: stage === i ? '800' : '400' }]}>
            {i ? '→ ' : ''}
            {s}
          </Text>
        ))}
      </View>
      {stage === 0 ? (
        <Animated.View entering={FadeIn} style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 5 }}>
          {Array.from({ length: 26 }, (_, i) => (
            <View key={i} style={[styles.dot, { width: 12, height: 12, backgroundColor: [C.electric, C.violet, C.success][i % 3] }]} />
          ))}
        </Animated.View>
      ) : (
        <View style={{ flexDirection: 'row', gap: S.sm }}>
          {groups.map((g, i) => {
            const out = stage === 2 && g.n <= 8;
            return (
              <Animated.View key={g.c} entering={FadeInDown.delay(i * 120)} style={[styles.bucket, { borderColor: [C.electric, C.violet, C.success][i], opacity: out ? 0.25 : 1 }]}>
                <Text style={[T.label, { color: C.ice }]}>{g.c}</Text>
                <Text style={[T.mono, { fontSize: 18, fontWeight: '800' }]}>{g.n}</Text>
                {out && <Text style={[T.label, { color: C.danger }]}>fuera</Text>}
              </Animated.View>
            );
          })}
        </View>
      )}
    </View>
  );
}

function MiniTable({ name, cols, hot }: { name: string; cols: string[]; hot?: string }) {
  return (
    <View style={styles.mini}>
      <Text style={[T.label, { color: C.cyan, marginBottom: 4 }]}>{name}</Text>
      {cols.map((c) => (
        <Text key={c} style={[styles.miniCol, c === hot && { color: C.void, backgroundColor: C.cyan, fontWeight: '800' }]}>
          {c}
        </Text>
      ))}
    </View>
  );
}

function ForeignKey() {
  const on = useTick(2, 1500) === 1;
  return (
    <View style={[styles.box, { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }]}>
      <Animated.View entering={FadeInLeft}>
        <MiniTable name="pedidos" cols={['id', 'cliente_id', 'cantidad']} hot={on ? 'cliente_id' : undefined} />
      </Animated.View>
      <View style={{ alignItems: 'center', flex: 1 }}>
        <Text style={[T.mono, { color: on ? C.cyan : C.edgeStrong, fontSize: 22 }]}>──▶</Text>
        <Text style={[T.label, { textAlign: 'center' }]}>{on ? 'apunta a' : ' '}</Text>
      </View>
      <Animated.View entering={FadeInLeft.delay(300)}>
        <MiniTable name="clientes" cols={['id', 'nombre', 'email']} hot={on ? 'id' : undefined} />
      </Animated.View>
    </View>
  );
}

function Alias() {
  return (
    <View style={[styles.box, { gap: 8 }]}>
      {[
        ['pedidos', 'p'],
        ['productos', 'pr'],
      ].map(([t, a], i) => (
        <Animated.View key={t} entering={FadeInLeft.delay(i * 400)} style={styles.part}>
          <Text style={[T.mono, { fontSize: 14 }]}>
            {t} <Text style={{ color: C.cyan, fontWeight: '800' }}>{a}</Text>
          </Text>
          <Text style={T.label}>
            «{a}» es un apodo de {t}: {a}.cantidad = {t}.cantidad
          </Text>
        </Animated.View>
      ))}
    </View>
  );
}

function Dml() {
  const k = useTick(3, 1700);
  const ops = [
    { kw: 'INSERT', say: 'añade una fila', color: C.success },
    { kw: 'UPDATE', say: 'cambia valores', color: C.warning },
    { kw: 'DELETE', say: 'borra filas', color: C.danger },
  ];
  const rows = ['Ana · Madrid', 'Luis · Sevilla', 'Marta · Bilbao'];
  return (
    <View style={[styles.box, { gap: S.md }]}>
      <View style={{ flexDirection: 'row', gap: 6 }}>
        {ops.map((o, i) => (
          <View key={o.kw} style={[styles.op, k === i && { borderColor: o.color, backgroundColor: o.color + '22' }]}>
            <Text style={[T.mono, { color: o.color, fontWeight: '800', fontSize: 13 }]}>{o.kw}</Text>
            <Text style={T.label}>{o.say}</Text>
          </View>
        ))}
      </View>
      <View style={styles.grid}>
        {rows.map((r, i) => {
          const del = k === 2 && i === 1;
          const upd = k === 1 && i === 0;
          return (
            <Text key={r} style={[styles.gRow, del && { textDecorationLine: 'line-through', color: C.danger }, upd && { color: C.warning }]}>
              {upd ? 'Ana · Valencia' : r}
            </Text>
          );
        })}
        {k === 0 && (
          <Animated.Text entering={FadeInDown} style={[styles.gRow, { color: C.success }]}>
            + Noa · Málaga
          </Animated.Text>
        )}
      </View>
    </View>
  );
}

function Transaction() {
  const k = useTick(2, 2600);
  const commit = k === 0;
  return (
    <View style={[styles.box, { gap: 8 }]}>
      {['BEGIN;', 'UPDATE cuentas SET saldo = saldo - 100 WHERE id = 1;', 'UPDATE cuentas SET saldo = saldo + 100 WHERE id = 2;'].map((l, i) => (
        <Animated.Text key={`${k}-${i}`} entering={FadeInLeft.delay(i * 350)} style={[T.mono, { fontSize: 12 }]}>
          {l}
        </Animated.Text>
      ))}
      <Animated.View key={`end-${k}`} entering={ZoomIn.delay(1150)} style={[styles.part, { borderColor: commit ? C.success : C.warning }]}>
        <Text style={[T.mono, { color: commit ? C.success : C.warning, fontWeight: '800' }]}>{commit ? 'COMMIT;' : 'ROLLBACK;'}</Text>
        <Text style={T.label}>{commit ? 'los dos cambios se guardan juntos ✓' : 'los dos cambios se deshacen: como si nada ↺'}</Text>
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { padding: S.lg, borderRadius: 16, borderWidth: 1, borderColor: C.edge, backgroundColor: 'rgba(3,6,13,0.5)' },
  rowBetween: { flexDirection: 'row', justifyContent: 'space-between', alignSelf: 'stretch' },
  part: { gap: 4, padding: 10, borderRadius: 10, borderWidth: 1, borderColor: C.edge },
  nullCard: { flex: 1, alignItems: 'center', gap: 6, paddingVertical: S.lg, borderRadius: 12, borderWidth: 1.5, backgroundColor: 'rgba(47,123,255,0.06)' },
  dot: { width: 16, height: 16, borderRadius: 4, backgroundColor: C.electric },
  result: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: S.lg, paddingVertical: S.sm, borderRadius: 12, borderWidth: 1, borderColor: C.cyan },
  bucket: { flex: 1, alignItems: 'center', gap: 4, paddingVertical: S.md, borderRadius: 12, borderWidth: 1.5 },
  mini: { padding: 8, borderRadius: 10, borderWidth: 1, borderColor: C.edgeStrong, minWidth: 104 },
  miniCol: { fontFamily: MONO, fontSize: 12.5, color: C.ice, paddingVertical: 3, paddingHorizontal: 6, borderRadius: 6 },
  op: { flex: 1, alignItems: 'center', gap: 2, padding: 8, borderRadius: 10, borderWidth: 1, borderColor: C.edge },
  grid: { borderWidth: 1, borderColor: C.edgeStrong, borderRadius: 10, overflow: 'hidden' },
  gRow: { fontFamily: MONO, fontSize: 13, color: C.ice, padding: 8, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: C.edge },
});

