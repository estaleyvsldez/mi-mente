import { useEffect, useMemo, useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View, useWindowDimensions, type TextInputInstance } from 'react-native';
import Animated, { FadeIn } from 'react-native-reanimated';
import type { RecallResponse, RecallTask, Stimulus } from '../../domain/core/types';
import { Icon } from '../../ui/components/Icon';
import { Row, T } from '../../ui/components/primitives';
import { describeStimulus, StimulusView } from '../../ui/components/Stimulus';
import { haptic, playSound } from '../../ui/feedback';
import { useTheme } from '../../ui/theme/ThemeContext';
import { FONTS, RADIUS, SPACE } from '../../ui/theme/tokens';
import { GridBoard, type BoardCell } from './GridBoard';

export interface RecallProps<K extends RecallTask['type']> {
  task: Extract<RecallTask, { type: K }>;
  onChange: (r: RecallResponse) => void;
  /** Algunas tareas (sondeos, preguntas) avisan cuando se ha respondido todo. */
  onComplete?: () => void;
}

function tap() {
  haptic('selection');
  playSound('tap');
}

// ---------------------------------------------------------------------------
// Teclado numérico
// ---------------------------------------------------------------------------

export function KeypadRecall({ task, onChange }: RecallProps<'keypad'>) {
  const t = useTheme();
  const [groups, setGroups] = useState<string[]>(() => task.expectedGroups.map(() => ''));
  const [active, setActive] = useState(0);
  useEffect(() => onChange({ type: 'keypad', groups }), [groups, onChange]);
  const press = (key: string) => {
    tap();
    setGroups((g) => {
      const next = g.slice();
      const cur = next[active];
      if (key === 'del') next[active] = cur.slice(0, -1);
      else if (key === ' ') next[active] = cur && !cur.endsWith(' ') ? `${cur} ` : cur;
      else if (cur.replace(/\s/g, '').length < 60) next[active] = cur + key;
      return next;
    });
  };
  const keys = ['1', '2', '3', '4', '5', '6', '7', '8', '9', task.tokenized ? ' ' : '', '0', 'del'];
  return (
    <View style={{ gap: SPACE.md }}>
      {task.expectedGroups.length > 1 ? (
        <Row gap={SPACE.sm} style={{ flexWrap: 'wrap' }}>
          {task.prompts.map((p, i) => (
            <Pressable
              key={p}
              accessibilityRole="tab"
              accessibilityState={{ selected: active === i }}
              onPress={() => setActive(i)}
              style={[styles.tab, { backgroundColor: active === i ? t.accentSoft : t.surface, borderColor: active === i ? t.accent : t.border }]}
            >
              <T variant="small" style={{ color: active === i ? t.accent : t.text, fontFamily: FONTS.bodySemibold }}>
                {p}
              </T>
            </Pressable>
          ))}
        </Row>
      ) : null}
      <View
        style={[styles.display, { backgroundColor: t.surface, borderColor: t.border }]}
        accessible
        accessibilityLabel={`${task.prompts[active]}: ${groups[active] || 'vacío'}`}
        accessibilityLiveRegion="polite"
      >
        <Text
          style={{ fontFamily: FONTS.displayBold, fontSize: 34, letterSpacing: 4, color: groups[active] ? t.text : t.textFaint, textAlign: 'center' }}
          adjustsFontSizeToFit
          numberOfLines={2}
        >
          {groups[active] || '—'}
        </Text>
      </View>
      <View style={styles.keypad}>
        {keys.map((k, i) =>
          k === '' ? (
            <View key={i} style={styles.key} />
          ) : (
            <Pressable
              key={i}
              accessibilityRole="button"
              accessibilityLabel={k === 'del' ? 'Borrar' : k === ' ' ? 'Separador' : k}
              onPress={() => press(k)}
              style={({ pressed }) => [styles.key, { backgroundColor: pressed ? t.surfaceRaised : t.surface, borderColor: t.border }]}
            >
              {k === 'del' ? (
                <Icon name="undo" size={24} />
              ) : (
                <Text style={{ fontFamily: FONTS.display, fontSize: k === ' ' ? 20 : 28, color: t.text }}>{k === ' ' ? '␣' : k}</Text>
              )}
            </Pressable>
          ),
        )}
      </View>
      {task.expectedGroups.length > 1 && active < task.expectedGroups.length - 1 ? (
        <Pressable onPress={() => setActive(active + 1)} accessibilityRole="button" style={{ alignSelf: 'center', padding: SPACE.sm }}>
          <T tone="accent" variant="bodyStrong">
            Siguiente secuencia →
          </T>
        </Pressable>
      ) : null}
    </View>
  );
}

// ---------------------------------------------------------------------------
// Selección ordenada
// ---------------------------------------------------------------------------

function OptionTile({
  stimulus,
  onPress,
  state,
  badge,
  size,
}: {
  stimulus: Stimulus;
  onPress: () => void;
  state: 'idle' | 'selected' | 'used';
  badge?: string;
  size: number;
}) {
  const t = useTheme();
  const isWord = stimulus.kind === 'word';
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={describeStimulus(stimulus)}
      accessibilityState={{ selected: state === 'selected', disabled: state === 'used' }}
      disabled={state === 'used'}
      onPress={onPress}
      style={({ pressed }) => [
        styles.option,
        isWord ? { paddingHorizontal: 14, minHeight: 48 } : { width: size, height: size },
        {
          backgroundColor: state === 'selected' ? t.accentSoft : t.surface,
          borderColor: state === 'selected' ? t.accent : t.border,
          opacity: state === 'used' ? 0.3 : pressed ? 0.75 : 1,
        },
      ]}
    >
      {stimulus.kind === 'color' ? (
        <View style={{ width: size - 16, height: size - 16, borderRadius: RADIUS.md, backgroundColor: stimulus.hex }} />
      ) : (
        <View style={!isWord ? { transform: [{ scale: Math.min(1, (size - 6) / 64) }] } : undefined}>
          <StimulusView stimulus={stimulus} size={isWord ? 'sm' : 'md'} />
        </View>
      )}
      {badge ? (
        <View style={[styles.optionBadge, { backgroundColor: t.accent }]}>
          <Text style={{ color: t.accentText, fontFamily: FONTS.displayBold, fontSize: 12 }}>{badge}</Text>
        </View>
      ) : null}
    </Pressable>
  );
}

function useTileSize(count: number): number {
  const { width } = useWindowDimensions();
  const cols = count <= 6 ? 3 : count <= 12 ? 4 : 5;
  return Math.min(96, Math.floor((width - 32 - SPACE.sm * (cols - 1)) / cols));
}

export function OrderedPickRecall({ task, onChange }: RecallProps<'ordered-pick'>) {
  const t = useTheme();
  const [picked, setPicked] = useState<number[]>([]);
  const size = useTileSize(task.options.length);
  const max = task.expectedKeys.length;
  useEffect(() => onChange({ type: 'ordered-pick', keys: picked.map((i) => task.options[i].key) }), [picked, task.options, onChange]);
  return (
    <View style={{ gap: SPACE.lg }}>
      <View style={[styles.slots, { backgroundColor: t.surface, borderColor: t.border }]} accessibilityLabel={`Respuesta: ${picked.length} de ${max}`}>
        {/* Las casillas se reparten en varias filas para que todas las posiciones estén siempre a la vista. */}
        <View style={{ flex: 1, flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
          {Array.from({ length: max }, (_, i) => {
            const s = picked[i] !== undefined ? task.options[picked[i]] : null;
            return (
              <View key={i} style={[styles.slot, { borderColor: s ? t.accent : t.border, backgroundColor: s ? t.surfaceAlt : 'transparent' }]}>
                {s ? (
                  s.kind === 'color' ? (
                    <View style={{ width: 30, height: 30, borderRadius: 8, backgroundColor: s.hex }} />
                  ) : (
                    <StimulusView stimulus={s} size="sm" />
                  )
                ) : (
                  <T variant="small" tone="faint">
                    {i + 1}
                  </T>
                )}
              </View>
            );
          })}
        </View>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Deshacer"
          onPress={() => setPicked((p) => p.slice(0, -1))}
          disabled={!picked.length}
          style={{ padding: 8, opacity: picked.length ? 1 : 0.3 }}
        >
          <Icon name="undo" size={22} />
        </Pressable>
      </View>
      <View style={styles.options}>
        {task.options.map((o, i) => {
          const used = !task.allowRepeats && picked.includes(i);
          const position = picked.lastIndexOf(i);
          return (
            <OptionTile
              key={`${o.key}-${i}`}
              stimulus={o}
              size={size}
              state={used ? 'used' : 'idle'}
              badge={task.allowRepeats && position >= 0 ? String(position + 1) : undefined}
              onPress={() => {
                if (picked.length >= max) return haptic('error');
                tap();
                setPicked((p) => [...p, i]);
              }}
            />
          );
        })}
      </View>
    </View>
  );
}

// ---------------------------------------------------------------------------
// Selección de conjunto
// ---------------------------------------------------------------------------

export function SetSelectRecall({ task, onChange }: RecallProps<'set-select'>) {
  const [selected, setSelected] = useState<string[]>([]);
  const size = useTileSize(task.options.length);
  useEffect(() => onChange({ type: 'set-select', keys: selected }), [selected, onChange]);
  return (
    <View style={{ gap: SPACE.md }}>
      <T variant="small" tone="muted" accessibilityLiveRegion="polite">
        {task.prompt} · {selected.length} seleccionado{selected.length === 1 ? '' : 's'}
      </T>
      <View style={styles.options}>
        {task.options.map((o) => {
          const on = selected.includes(o.key);
          return (
            <OptionTile
              key={o.key}
              stimulus={o}
              size={size}
              state={on ? 'selected' : 'idle'}
              onPress={() => {
                tap();
                setSelected((s) => (on ? s.filter((k) => k !== o.key) : [...s, o.key]));
              }}
            />
          );
        })}
      </View>
    </View>
  );
}

// ---------------------------------------------------------------------------
// Cuadrícula
// ---------------------------------------------------------------------------

export function GridRecall({ task, onChange }: RecallProps<'grid'>) {
  const [cells, setCells] = useState<number[]>([]);
  useEffect(() => onChange({ type: 'grid', cells }), [cells, onChange]);
  const board: Record<number, BoardCell> = {};
  cells.forEach((c, i) => (board[c] = { state: 'selected', badge: task.ordered ? String(i + 1) : undefined }));
  return (
    <View style={{ gap: SPACE.md }}>
      <Row style={{ justifyContent: 'space-between' }}>
        <T variant="small" tone="muted">
          {cells.length} de {task.expectedCells.length} casillas
        </T>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Deshacer"
          onPress={() => setCells((c) => c.slice(0, -1))}
          disabled={!cells.length}
          style={{ padding: 6, opacity: cells.length ? 1 : 0.3 }}
        >
          <Icon name="undo" size={22} />
        </Pressable>
      </Row>
      <GridBoard
        rows={task.rows}
        cols={task.cols}
        cells={board}
        onPressCell={(i) => {
          tap();
          setCells((c) => {
            if (c.includes(i)) return task.ordered ? (c[c.length - 1] === i ? c.slice(0, -1) : c) : c.filter((x) => x !== i);
            return c.length >= task.expectedCells.length + (task.ordered ? 0 : 3) ? c : [...c, i];
          });
        }}
      />
    </View>
  );
}

export function GridPlaceRecall({ task, onChange }: RecallProps<'grid-place'>) {
  const t = useTheme();
  const [placement, setPlacement] = useState<Record<number, string>>({});
  const [brush, setBrush] = useState<string>(task.palette[0]?.key ?? '');
  const expectedValues = Object.values(task.expected);
  const uniqueItems = new Set(expectedValues).size === expectedValues.length;
  const byKey = useMemo(() => new Map(task.palette.map((p) => [p.key, p])), [task.palette]);
  useEffect(() => onChange({ type: 'grid-place', placement }), [placement, onChange]);
  const placedKeys = new Set(Object.values(placement));
  const board: Record<number, BoardCell> = {};
  for (const [cell, key] of Object.entries(placement)) board[Number(cell)] = { stimulus: byKey.get(key), state: 'selected' };
  const nextBrush = (after: Record<number, string>) => {
    if (!uniqueItems) return;
    const used = new Set(Object.values(after));
    const free = task.palette.find((p) => !used.has(p.key));
    if (free) setBrush(free.key);
  };
  return (
    <View style={{ gap: SPACE.lg }}>
      <GridBoard
        rows={task.rows}
        cols={task.cols}
        cells={board}
        onPressCell={(cell) => {
          tap();
          setPlacement((p) => {
            const next = { ...p };
            if (next[cell] === brush) delete next[cell];
            else {
              if (uniqueItems) for (const [c, k] of Object.entries(next)) if (k === brush) delete next[Number(c)];
              next[cell] = brush;
            }
            nextBrush(next);
            return next;
          });
        }}
      />
      <View>
        <T variant="caption" tone="muted" style={{ marginBottom: SPACE.sm }}>
          {uniqueItems ? 'Elige un elemento y toca su casilla' : 'Elige un color y pinta las casillas'}
        </T>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: SPACE.sm }}>
          {task.palette.map((p) => {
            const active = brush === p.key;
            const used = uniqueItems && placedKeys.has(p.key);
            return (
              <Pressable
                key={p.key}
                accessibilityRole="button"
                accessibilityLabel={`${describeStimulus(p)}${used ? ', colocado' : ''}`}
                accessibilityState={{ selected: active }}
                onPress={() => {
                  haptic('selection');
                  setBrush(p.key);
                }}
                style={[
                  styles.paletteItem,
                  { borderColor: active ? t.accent : t.border, backgroundColor: active ? t.accentSoft : t.surface, opacity: used && !active ? 0.4 : 1 },
                ]}
              >
                {p.kind === 'color' ? (
                  <View style={{ width: 40, height: 40, borderRadius: 10, backgroundColor: p.hex }} />
                ) : (
                  <StimulusView stimulus={p} size="sm" />
                )}
              </Pressable>
            );
          })}
        </ScrollView>
      </View>
    </View>
  );
}

// ---------------------------------------------------------------------------
// Sondeos sí/no
// ---------------------------------------------------------------------------

export function ProbesRecall({ task, onChange, onComplete }: RecallProps<'probes'>) {
  const t = useTheme();
  const [answers, setAnswers] = useState<Array<boolean | null>>(() => task.probes.map(() => null));
  const [index, setIndex] = useState(0);
  useEffect(() => onChange({ type: 'probes', answers }), [answers, onChange]);
  const answer = (v: boolean) => {
    tap();
    const next = answers.slice();
    next[index] = v;
    setAnswers(next);
    // Se notifica ya (sin esperar al efecto) para que el envío automático incluya esta respuesta.
    onChange({ type: 'probes', answers: next });
    if (index < task.probes.length - 1) setIndex(index + 1);
    else onComplete?.();
  };
  const probe = task.probes[index];
  return (
    <View style={{ gap: SPACE.lg, alignItems: 'center' }}>
      <T variant="small" tone="muted">
        Imagen {index + 1} de {task.probes.length}
      </T>
      <Animated.View key={index} entering={FadeIn.duration(160)} style={[styles.probe, { backgroundColor: t.stimulusBg, borderColor: t.border }]}>
        <StimulusView stimulus={probe.stimulus} size="lg" />
      </Animated.View>
      <Row gap={SPACE.md} style={{ alignSelf: 'stretch' }}>
        <ChoiceButton label="No la vi" icon="cross" color={t.danger} onPress={() => answer(false)} />
        <ChoiceButton label="Sí, la vi" icon="check" color={t.success} onPress={() => answer(true)} />
      </Row>
      {index > 0 ? (
        <Pressable onPress={() => setIndex(index - 1)} accessibilityRole="button" style={{ padding: SPACE.sm }}>
          <T tone="muted" variant="small">
            ← Anterior
          </T>
        </Pressable>
      ) : null}
    </View>
  );
}

function ChoiceButton({ label, icon, color, onPress }: { label: string; icon: 'check' | 'cross'; color: string; onPress: () => void }) {
  const t = useTheme();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      style={({ pressed }) => [styles.choice, { borderColor: color, backgroundColor: pressed ? t.surfaceAlt : t.surface }]}
    >
      <Icon name={icon} size={22} color={color} strokeWidth={2.4} />
      <T variant="bodyStrong">{label}</T>
    </Pressable>
  );
}

// ---------------------------------------------------------------------------
// Recuerdo libre escrito
// ---------------------------------------------------------------------------

export function TextRecall({ task, onChange }: RecallProps<'text-recall'>) {
  const t = useTheme();
  const [words, setWords] = useState<string[]>([]);
  const [draft, setDraft] = useState('');
  const input = useRef<TextInputInstance>(null);
  useEffect(
    () => onChange({ type: 'text-recall', words: draft.trim() ? [...words, ...draft.split(/[\s,]+/).filter(Boolean)] : words }),
    [words, draft, onChange],
  );
  const addFrom = (text: string) => {
    const parts = text
      .split(/[\s,]+/)
      .map((w) => w.trim())
      .filter(Boolean);
    if (parts.length) {
      tap();
      setWords((w) => [...w, ...parts]);
    }
    setDraft('');
    input.current?.focus();
  };
  const commit = () => addFrom(draft);
  return (
    <View style={{ gap: SPACE.md }}>
      <Row gap={SPACE.sm}>
        <TextInput
          ref={input}
          value={draft}
          onChangeText={(v) => (/[\s,]$/.test(v) ? addFrom(v) : setDraft(v))}
          onSubmitEditing={commit}
          submitBehavior="submit"
          autoFocus
          autoCapitalize="none"
          autoCorrect={false}
          spellCheck={false}
          returnKeyType="next"
          placeholder="Escribe una palabra"
          placeholderTextColor={t.textFaint}
          accessibilityLabel="Palabra recordada"
          style={[styles.input, { color: t.text, backgroundColor: t.surface, borderColor: t.border }]}
        />
        <Pressable accessibilityRole="button" accessibilityLabel="Añadir palabra" onPress={commit} style={[styles.addButton, { backgroundColor: t.accent }]}>
          <Icon name="plus" size={22} color={t.accentText} />
        </Pressable>
      </Row>
      <T variant="small" tone="muted">
        {words.length} palabra{words.length === 1 ? '' : 's'} · objetivo: {task.expectedWords.length}
      </T>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: SPACE.sm }}>
        {words.map((w, i) => (
          <Pressable
            key={`${w}-${i}`}
            accessibilityRole="button"
            accessibilityLabel={`${w}. Toca para quitar`}
            onPress={() => setWords((ws) => ws.filter((_, j) => j !== i))}
            style={[styles.wordChip, { backgroundColor: t.surfaceAlt, borderColor: t.border }]}
          >
            <T variant="bodyStrong">{w}</T>
            <Icon name="close" size={14} color={t.textMuted} />
          </Pressable>
        ))}
      </View>
    </View>
  );
}

// ---------------------------------------------------------------------------
// Preguntas de opción múltiple
// ---------------------------------------------------------------------------

export function QuestionsRecall({ task, onChange, onComplete }: RecallProps<'questions'>) {
  const t = useTheme();
  const [answers, setAnswers] = useState<Array<string | null>>(() => task.questions.map(() => null));
  const [index, setIndex] = useState(0);
  const size = useTileSize(4);
  useEffect(() => onChange({ type: 'questions', answers }), [answers, onChange]);
  const q = task.questions[index];
  const choose = (key: string) => {
    tap();
    const next = answers.slice();
    next[index] = key;
    setAnswers(next);
    setTimeout(() => {
      if (index < task.questions.length - 1) setIndex(index + 1);
      else onComplete?.();
    }, 180);
  };
  const allWords = q.options.every((o) => o.kind === 'word');
  return (
    <View style={{ gap: SPACE.lg }}>
      <Row style={{ justifyContent: 'space-between' }}>
        <T variant="small" tone="muted">
          Pregunta {index + 1} de {task.questions.length}
        </T>
        <Row gap={SPACE.xs}>
          {task.questions.map((_, i) => (
            <Pressable key={i} accessibilityLabel={`Ir a la pregunta ${i + 1}`} onPress={() => setIndex(i)} hitSlop={6}>
              <View
                style={{
                  width: i === index ? 16 : 7,
                  height: 7,
                  borderRadius: 4,
                  backgroundColor: answers[i] ? t.accent : i === index ? t.text : t.borderStrong,
                }}
              />
            </Pressable>
          ))}
        </Row>
      </Row>
      <Animated.View key={index} entering={FadeIn.duration(160)} style={{ gap: SPACE.lg }}>
        <T variant="heading" accessibilityRole="header">
          {q.prompt}
        </T>
        {q.cue ? (
          <View style={[styles.probe, { alignSelf: 'center', backgroundColor: t.stimulusBg, borderColor: t.border, padding: SPACE.md }]}>
            <StimulusView stimulus={q.cue} size="lg" />
          </View>
        ) : null}
        <View style={allWords ? { gap: SPACE.sm } : styles.options}>
          {q.options.map((o) =>
            allWords ? (
              <Pressable
                key={o.key}
                accessibilityRole="button"
                accessibilityState={{ selected: answers[index] === o.key }}
                accessibilityLabel={describeStimulus(o)}
                onPress={() => choose(o.key)}
                style={({ pressed }) => [
                  styles.answer,
                  {
                    borderColor: answers[index] === o.key ? t.accent : t.border,
                    backgroundColor: answers[index] === o.key ? t.accentSoft : pressed ? t.surfaceAlt : t.surface,
                  },
                ]}
              >
                <T variant="bodyStrong">{describeStimulus(o)}</T>
              </Pressable>
            ) : (
              <OptionTile key={o.key} stimulus={o} size={size} state={answers[index] === o.key ? 'selected' : 'idle'} onPress={() => choose(o.key)} />
            ),
          )}
        </View>
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  tab: { borderWidth: 1, borderRadius: RADIUS.pill, paddingHorizontal: 12, paddingVertical: 6 },
  display: { borderWidth: 1, borderRadius: RADIUS.lg, minHeight: 76, alignItems: 'center', justifyContent: 'center', paddingHorizontal: SPACE.md },
  keypad: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACE.sm, justifyContent: 'center' },
  key: {
    width: '31%',
    height: 60,
    borderRadius: RADIUS.md,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: 'transparent',
    alignItems: 'center',
    justifyContent: 'center',
  },
  slots: { flexDirection: 'row', alignItems: 'center', borderWidth: 1, borderRadius: RADIUS.lg, padding: SPACE.sm, gap: SPACE.sm, minHeight: 64 },
  slot: {
    minWidth: 46,
    height: 46,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderStyle: 'dashed',
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
  },
  options: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACE.sm, justifyContent: 'center' },
  option: { borderRadius: RADIUS.md, borderWidth: 1, alignItems: 'center', justifyContent: 'center' },
  optionBadge: {
    position: 'absolute',
    top: 4,
    right: 4,
    minWidth: 18,
    height: 18,
    borderRadius: 9,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
  },
  paletteItem: { width: 58, height: 58, borderRadius: RADIUS.md, borderWidth: 1.5, alignItems: 'center', justifyContent: 'center' },
  probe: { borderRadius: RADIUS.xl, borderWidth: 1, padding: SPACE.lg, alignItems: 'center', justifyContent: 'center' },
  choice: {
    flex: 1,
    minHeight: 60,
    borderRadius: RADIUS.md,
    borderWidth: 1.5,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: SPACE.sm,
  },
  input: { flex: 1, height: 52, borderRadius: RADIUS.md, borderWidth: 1, paddingHorizontal: SPACE.lg, fontSize: 17, fontFamily: FONTS.bodyMedium },
  addButton: { width: 52, height: 52, borderRadius: RADIUS.md, alignItems: 'center', justifyContent: 'center' },
  wordChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    borderRadius: RADIUS.pill,
    borderWidth: StyleSheet.hairlineWidth,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  answer: { minHeight: 52, borderRadius: RADIUS.md, borderWidth: 1, paddingHorizontal: SPACE.lg, justifyContent: 'center' },
});
