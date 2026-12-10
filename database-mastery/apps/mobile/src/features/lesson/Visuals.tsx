import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, FadeInDown, FadeInLeft, FadeInRight, ZoomIn } from 'react-native-reanimated';

import { C, S, T, MONO } from '../../theme';
import { CityVisual, type CityVisualKind } from './CityVisuals';

/**
 * Explanatory animations for "say" steps. They illustrate concepts (a shop, a sheet, the parts of a query); they never
 * pretend to be query results — real data always comes from the lab.
 */
export function ConceptVisual({ kind }: { kind: 'store' | 'sheet' | 'select' | CityVisualKind }) {
  if (kind === 'store') return <StoreVisual />;
  if (kind !== 'sheet' && kind !== 'select') return <CityVisual kind={kind} />;
  if (kind === 'sheet') return <SheetVisual />;
  return <SelectVisual />;
}

const PEOPLE = [
  { n: 'Ana', c: 'Madrid', e: 'ana@…' },
  { n: 'Luis', c: 'Sevilla', e: 'luis@…' },
  { n: 'Marta', c: 'Bilbao', e: 'marta@…' },
];

function StoreVisual() {
  return (
    <View style={styles.box}>
      <Animated.View entering={ZoomIn.duration(400)} style={styles.shop}>
        <Text style={{ fontSize: 34 }}>🏪</Text>
        <Text style={T.label}>Tu tienda</Text>
      </Animated.View>
      <View style={{ gap: 8, flex: 1 }}>
        {PEOPLE.map((p, i) => (
          <Animated.View key={p.n} entering={FadeInRight.delay(350 + i * 350).duration(380)} style={styles.card}>
            <Text style={{ fontSize: 18 }}>👤</Text>
            <View>
              <Text style={[T.body, { fontSize: 14, fontWeight: '700' }]}>{p.n}</Text>
              <Text style={T.label}>
                {p.c} · {p.e}
              </Text>
            </View>
          </Animated.View>
        ))}
      </View>
    </View>
  );
}

function SheetVisual() {
  const cols = ['nombre', 'ciudad', 'email'];
  return (
    <View style={[styles.box, { flexDirection: 'column', alignItems: 'stretch' }]}>
      <Animated.Text entering={FadeIn.duration(300)} style={[T.label, { color: C.cyan, marginBottom: 6 }]}>
        TABLA clientes
      </Animated.Text>
      <View style={styles.grid}>
        <View style={[styles.gRow, { backgroundColor: 'rgba(47,123,255,0.2)' }]}>
          {cols.map((c, i) => (
            <Animated.Text key={c} entering={FadeInDown.delay(200 + i * 150)} style={[styles.gCell, styles.gHead]}>
              {c}
            </Animated.Text>
          ))}
        </View>
        {PEOPLE.map((p, r) => (
          <Animated.View key={p.n} entering={FadeInLeft.delay(800 + r * 260).duration(320)} style={styles.gRow}>
            <Text style={styles.gCell}>{p.n}</Text>
            <Text style={styles.gCell}>{p.c}</Text>
            <Text style={styles.gCell}>{p.e}</Text>
          </Animated.View>
        ))}
      </View>
      <Animated.View entering={FadeIn.delay(1800)} style={styles.legend}>
        <Text style={[T.label, { color: C.cyan }]}>↕ fila = un cliente</Text>
        <Text style={[T.label, { color: C.success }]}>↔ columna = un dato</Text>
      </Animated.View>
    </View>
  );
}

function SelectVisual() {
  const parts = [
    { kw: 'SELECT', val: 'nombre', say: 'muéstrame…', color: C.violet },
    { kw: 'FROM', val: 'clientes', say: 'de esta tabla…', color: C.electric },
    { kw: 'WHERE', val: "ciudad = 'Sevilla'", say: 'solo si se cumple…', color: C.success },
  ];
  const [k, setK] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setK((v) => (v + 1) % 4), 1100);
    return () => clearInterval(id);
  }, []);
  return (
    <View style={[styles.box, { flexDirection: 'column', alignItems: 'stretch', gap: 8 }]}>
      {parts.map((p, i) => (
        <Animated.View key={p.kw} entering={FadeInLeft.delay(i * 300)} style={[styles.part, k === i && { borderColor: p.color, backgroundColor: p.color + '22' }]}>
          <Text style={[T.mono, { color: p.color, fontWeight: '800', width: 70 }]}>{p.kw}</Text>
          <Text style={[T.mono, { flex: 1 }]}>{p.val}</Text>
          <Text style={[T.label, { color: k === i ? C.ice : C.mist }]}>{p.say}</Text>
        </Animated.View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { flexDirection: 'row', alignItems: 'center', gap: S.lg, padding: S.lg, borderRadius: 16, borderWidth: 1, borderColor: C.edge, backgroundColor: 'rgba(3,6,13,0.5)' },
  shop: { alignItems: 'center', gap: 4, width: 80 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 8, borderRadius: 10, backgroundColor: 'rgba(47,123,255,0.14)', borderWidth: 1, borderColor: C.edge },
  grid: { borderWidth: 1, borderColor: C.edgeStrong, borderRadius: 10, overflow: 'hidden' },
  gRow: { flexDirection: 'row', borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: C.edge },
  gCell: { flex: 1, padding: 8, color: C.ice, fontSize: 12.5, fontFamily: MONO },
  gHead: { color: C.mist, fontWeight: '800' },
  legend: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 8 },
  part: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 10, borderRadius: 10, borderWidth: 1, borderColor: C.edge },
});
