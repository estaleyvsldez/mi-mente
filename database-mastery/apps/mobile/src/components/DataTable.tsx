import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';

import { C, S, T, MONO } from '../theme';

export type Mark = 'hit' | 'miss' | 'scan' | 'pick' | 'wrong' | undefined;

type Props = {
  columns: string[];
  rows: unknown[][];
  onTapColumn?: (name: string) => void;
  onTapRow?: (row: unknown[], index: number) => void;
  rowMarks?: Record<number, Mark>;
  columnMarks?: Record<string, Mark>;
  maxRows?: number;
  animate?: boolean;
  testID?: string;
};

const fmt = (v: unknown) => (v === null || v === undefined ? 'NULL' : typeof v === 'object' ? JSON.stringify(v) : String(v));
const markBg: Record<string, string> = {
  hit: 'rgba(56,232,160,0.16)',
  miss: 'rgba(90,111,146,0.10)',
  scan: 'rgba(63,224,255,0.22)',
  pick: 'rgba(63,224,255,0.20)',
  wrong: 'rgba(255,92,122,0.18)',
};

/** Result grid tuned for a phone: sticky header look, horizontal scroll, ≥44pt tap targets when interactive. */
export function DataTable({ columns, rows, onTapColumn, onTapRow, rowMarks, columnMarks, maxRows = 60, animate = true, testID }: Props) {
  const width = (c: string, i: number) => {
    const longest = Math.max(c.length, ...rows.slice(0, 30).map((r) => fmt(r[i]).length));
    return Math.min(220, Math.max(64, longest * 8.6 + 24));
  };
  const widths = columns.map(width);
  const shown = rows.slice(0, maxRows);
  return (
    <View style={styles.wrap} testID={testID}>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} bounces={false}>
        <View>
          <View style={styles.header}>
            {columns.map((c, i) => {
              const m = columnMarks?.[c];
              const cell = (
                <View key={c} style={[styles.cell, { width: widths[i] }, m && { backgroundColor: markBg[m] }]}>
                  <Text style={[styles.head, m === 'pick' && { color: C.cyan }]} numberOfLines={1}>
                    {c}
                  </Text>
                </View>
              );
              return onTapColumn ? (
                <Pressable
                  key={c}
                  onPress={() => onTapColumn(c)}
                  accessibilityRole="button"
                  accessibilityLabel={`Columna ${c}`}
                  testID={`col-${c}`}
                  style={({ pressed }) => [pressed && { opacity: 0.6 }]}
                >
                  {cell}
                </Pressable>
              ) : (
                cell
              );
            })}
          </View>
          {shown.map((r, ri) => {
            const m = rowMarks?.[ri];
            const content = (
              <View style={[styles.row, m && { backgroundColor: markBg[m] }, m === 'miss' && { opacity: 0.45 }]}>
                {columns.map((c, ci) => (
                  <View key={c} style={[styles.cell, { width: widths[ci] }, columnMarks?.[c] && { backgroundColor: markBg[columnMarks[c]!] }]}>
                    <Text style={[styles.val, r[ci] === null && { color: C.dim, fontStyle: 'italic' }]} numberOfLines={1}>
                      {fmt(r[ci])}
                    </Text>
                  </View>
                ))}
              </View>
            );
            const key = `${ri}`;
            const body = onTapRow ? (
              <Pressable onPress={() => onTapRow(r, ri)} accessibilityRole="button" accessibilityLabel={`Fila ${ri + 1}: ${r.map(fmt).join(', ')}`} testID={`row-${ri}`}>
                {content}
              </Pressable>
            ) : (
              content
            );
            return animate ? (
              <Animated.View key={key} entering={FadeInDown.delay(Math.min(ri, 12) * 35).duration(240)}>
                {body}
              </Animated.View>
            ) : (
              <View key={key}>{body}</View>
            );
          })}
        </View>
      </ScrollView>
      {rows.length > maxRows && <Text style={[T.label, { padding: S.sm }]}>… y {rows.length - maxRows} filas más</Text>}
      {rows.length === 0 && <Text style={[T.small, { padding: S.md }]}>La consulta no devolvió filas.</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { borderWidth: 1, borderColor: C.edge, borderRadius: 12, overflow: 'hidden', backgroundColor: 'rgba(3,6,13,0.55)' },
  header: { flexDirection: 'row', backgroundColor: 'rgba(47,123,255,0.16)', borderBottomWidth: 1, borderBottomColor: C.edge },
  row: { flexDirection: 'row', borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: 'rgba(80,180,255,0.12)', minHeight: 40 },
  cell: { paddingHorizontal: 10, paddingVertical: 10, justifyContent: 'center', minHeight: 44 },
  head: { color: C.mist, fontWeight: '700', fontSize: 13, fontFamily: MONO },
  val: { color: C.ice, fontSize: 13.5, fontFamily: MONO },
});
