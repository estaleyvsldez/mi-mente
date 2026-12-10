import { useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { haptic } from '../../components/ui';
import { C, S, MONO } from '../../theme';

const KEYS = ['SELECT', 'FROM', 'WHERE', 'AND', 'OR', 'ORDER BY', 'DESC', 'ASC', '*', ',', '=', '>', '<', "'", '(', ')', ';', 'LIMIT', 'IS NULL', 'IS NOT NULL', 'IN', 'BETWEEN', 'COUNT(*)', 'SUM(', 'AVG(', 'AS', 'GROUP BY', 'HAVING', 'JOIN', 'ON', 'INSERT INTO', 'VALUES', 'UPDATE', 'SET', 'DELETE', 'BEGIN;', 'COMMIT;', 'ROLLBACK;', 'CREATE INDEX', 'EXPLAIN'];
const SYMBOLS = new Set([',', '=', '>', '<', "'", '(', ')', ';', '*']);

type Props = {
  value: string;
  onChange: (v: string) => void;
  identifiers?: string[];
  minHeight?: number;
  testID?: string;
};

/**
 * Mobile SQL editor: native multiline TextInput (keeps iOS text selection, undo and Dynamic Type) plus a programmer
 * key row with SQL keywords, symbols and the lab's real table/column names. Decision G-03 in GAME_DESIGN_2.
 */
export function SqlEditor({ value, onChange, identifiers = [], minHeight = 132, testID }: Props) {
  const sel = useRef({ start: value.length, end: value.length });
  const [selection, setSelection] = useState<{ start: number; end: number } | undefined>(undefined);

  const insert = (tok: string) => {
    haptic.tap();
    const { start, end } = sel.current;
    const before = value.slice(0, start);
    const after = value.slice(end);
    // Punctuation sticks to the previous token; everything else gets a leading space. Keywords leave a trailing space.
    const attach = tok === ',' || tok === ';' || tok === ')';
    const needSpace = !attach && before.length > 0 && !/[\s(]$/.test(before);
    const body = tok === "'" ? "''" : tok;
    const trailing = (SYMBOLS.has(tok) && tok !== ',') || tok.endsWith('(') ? '' : ' ';
    const text = (needSpace ? ' ' : '') + body + trailing;
    const next = before + text + after;
    const caret = before.length + (tok === "'" ? text.length - 1 : text.length);
    onChange(next);
    sel.current = { start: caret, end: caret };
    setSelection({ start: caret, end: caret });
  };

  const keys = [...identifiers.slice(0, 20), ...KEYS];
  return (
    <View style={styles.wrap}>
      <TextInput
        testID={testID}
        value={value}
        onChangeText={(t) => {
          setSelection(undefined);
          onChange(t);
        }}
        onSelectionChange={(e) => (sel.current = e.nativeEvent.selection)}
        selection={selection}
        multiline
        autoCapitalize="none"
        autoCorrect={false}
        spellCheck={false}
        autoComplete="off"
        keyboardAppearance="dark"
        smartInsertDelete={false}
        textAlignVertical="top"
        placeholder="Escribe tu consulta SQL…"
        placeholderTextColor={C.dim}
        accessibilityLabel="Editor SQL"
        style={[styles.input, { minHeight }]}
      />
      <ScrollView horizontal showsHorizontalScrollIndicator={false} keyboardShouldPersistTaps="always" contentContainerStyle={styles.keys}>
        {keys.map((k, i) => {
          const ident = i < Math.min(identifiers.length, 20);
          return (
            <Pressable
              key={`${k}-${i}`}
              onPress={() => insert(k)}
              accessibilityRole="button"
              accessibilityLabel={`Insertar ${k}`}
              style={({ pressed }) => [styles.key, ident && styles.ident, pressed && { backgroundColor: 'rgba(63,224,255,0.25)' }]}
            >
              <Text style={[styles.keyText, ident && { color: C.success }]}>{k}</Text>
            </Pressable>
          );
        })}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { borderWidth: 1, borderColor: C.edgeStrong, borderRadius: 14, backgroundColor: 'rgba(3,6,13,0.75)', overflow: 'hidden' },
  input: { color: C.ice, fontFamily: MONO, fontSize: 15, lineHeight: 21, padding: S.md },
  keys: { gap: 6, padding: 8, borderTopWidth: 1, borderTopColor: C.edge, backgroundColor: 'rgba(11,27,54,0.9)' },
  key: { minHeight: 36, minWidth: 36, paddingHorizontal: 10, borderRadius: 8, justifyContent: 'center', alignItems: 'center', backgroundColor: 'rgba(47,123,255,0.16)', borderWidth: 1, borderColor: C.edge },
  ident: { backgroundColor: 'rgba(56,232,160,0.10)', borderColor: 'rgba(56,232,160,0.35)' },
  keyText: { color: C.ice, fontFamily: MONO, fontSize: 13, fontWeight: '600' },
});
