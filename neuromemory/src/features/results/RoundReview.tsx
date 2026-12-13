import { StyleSheet, View } from 'react-native';
import type { EvaluatedItem, Evaluation, Exercise, ItemStatus, RecallResponse, Stimulus } from '../../domain/core/types';
import { evaluateKeypad } from '../../domain/evaluation/evaluate';
import { Icon } from '../../ui/components/Icon';
import { Pill, Row, T } from '../../ui/components/primitives';
import { describeStimulus, StimulusView } from '../../ui/components/Stimulus';
import { useTheme } from '../../ui/theme/ThemeContext';
import { RADIUS, SPACE } from '../../ui/theme/tokens';
import { GridBoard, type BoardCell } from '../exercise/GridBoard';
import { stimulusIndex } from '../exercise/lookup';

export const STATUS_LABEL: Record<ItemStatus, string> = {
  correct: 'Correcto',
  misplaced: 'Posición equivocada',
  omitted: 'Olvidado',
  intrusion: 'No estaba',
  wrong: 'Incorrecto',
};

function useStatusColor() {
  const t = useTheme();
  return (s: ItemStatus) => ({ correct: t.success, misplaced: t.warning, omitted: t.textFaint, intrusion: t.danger, wrong: t.danger })[s];
}

/** Resumen de recuentos con leyenda (el estado nunca depende solo del color). */
export function EvaluationCounts({ evaluation }: { evaluation: Evaluation }) {
  const items: Array<[ItemStatus, number]> = [
    ['correct', evaluation.correct],
    ['misplaced', evaluation.misplaced],
    ['omitted', evaluation.omitted],
    ['intrusion', evaluation.intrusions],
    ['wrong', evaluation.wrong],
  ];
  return (
    <Row gap={SPACE.sm} style={{ flexWrap: 'wrap' }}>
      {items
        .filter(([, n]) => n > 0)
        .map(([s, n]) => (
          <Pill
            key={s}
            label={`${STATUS_LABEL[s]}: ${n}`}
            tone={s === 'correct' ? 'success' : s === 'misplaced' ? 'accent' : s === 'omitted' ? 'default' : 'danger'}
          />
        ))}
    </Row>
  );
}

function StatusMark({ status }: { status: ItemStatus }) {
  const color = useStatusColor()(status);
  const icon = status === 'correct' ? 'check' : status === 'misplaced' ? 'refresh' : status === 'omitted' ? 'minus' : 'cross';
  return (
    <View style={[styles.mark, { borderColor: color }]} accessibilityLabel={STATUS_LABEL[status]}>
      <Icon name={icon} size={14} color={color} strokeWidth={2.6} />
    </View>
  );
}

function Token({ value, lookup }: { value: string | null; lookup: Map<string, Stimulus> }) {
  const t = useTheme();
  if (value === null) return <T tone="faint">—</T>;
  const s = lookup.get(value);
  if (!s) return <T variant="bodyStrong">{value}</T>;
  if (s.kind === 'color') {
    return (
      <Row gap={6}>
        <View style={{ width: 22, height: 22, borderRadius: 6, backgroundColor: s.hex, borderWidth: 1, borderColor: t.border }} />
        <T variant="small">{s.name}</T>
      </Row>
    );
  }
  if (s.kind === 'image' || s.kind === 'cell') {
    return (
      <Row gap={6}>
        <StimulusView stimulus={s} size="sm" />
        <T variant="small" numberOfLines={1}>
          {describeStimulus(s)}
        </T>
      </Row>
    );
  }
  return <T variant="bodyStrong">{describeStimulus(s)}</T>;
}

function ItemList({ items, lookup, headers }: { items: EvaluatedItem[]; lookup: Map<string, Stimulus>; headers: [string, string] }) {
  const t = useTheme();
  return (
    <View style={{ gap: 2 }}>
      <Row style={{ paddingVertical: 6 }}>
        <View style={{ width: 28 }} />
        <T variant="caption" tone="muted" style={{ flex: 1 }}>
          {headers[0]}
        </T>
        <T variant="caption" tone="muted" style={{ flex: 1 }}>
          {headers[1]}
        </T>
      </Row>
      {items.map((it, i) => (
        <View
          key={i}
          style={[styles.itemRow, { borderTopColor: t.border }]}
          accessible
          accessibilityLabel={`${it.expected ? `Esperado ${lookup.get(it.expected) ? describeStimulus(lookup.get(it.expected)!) : it.expected}` : 'Sin elemento esperado'}. ${it.given ? `Respuesta ${lookup.get(it.given) ? describeStimulus(lookup.get(it.given)!) : it.given}` : 'Sin respuesta'}. ${STATUS_LABEL[it.status]}`}
        >
          <StatusMark status={it.status} />
          <View style={{ flex: 1 }}>
            <Token value={it.expected} lookup={lookup} />
          </View>
          <View style={{ flex: 1 }}>
            <Token value={it.given} lookup={lookup} />
          </View>
        </View>
      ))}
    </View>
  );
}

/** Representación visual de los errores de una ronda, adaptada a cada tipo de tarea. */
export function RoundReview({ exercise, response, evaluation }: { exercise: Exercise; response: RecallResponse; evaluation: Evaluation }) {
  const lookup = stimulusIndex(exercise);
  const task = exercise.recall;

  if (task.type === 'grid' && response.type === 'grid') {
    const given = new Set(response.cells);
    const expected = new Set(task.expectedCells);
    const cells: Record<number, BoardCell> = {};
    task.expectedCells.forEach((c, i) => {
      const ok = task.ordered ? response.cells[i] === c : given.has(c);
      cells[c] = { state: ok ? 'correct' : given.has(c) ? 'selected' : 'missed', badge: task.ordered ? String(i + 1) : undefined };
    });
    response.cells.forEach((c) => {
      if (!expected.has(c)) cells[c] = { state: 'wrong' };
    });
    return (
      <View style={{ gap: SPACE.md }}>
        <GridBoard rows={task.rows} cols={task.cols} cells={cells} maxWidth={260} />
        <Legend
          entries={[
            ['correct', task.ordered ? 'Correcta y en orden' : 'Correcta'],
            ...(task.ordered ? ([['misplaced', 'Correcta, en otro orden']] as Array<[ItemStatus, string]>) : []),
            ['omitted', 'Olvidada (borde)'],
            ['intrusion', 'No estaba'],
          ]}
        />
        {task.ordered ? <ItemList items={evaluation.items} lookup={lookup} headers={['Casilla esperada', 'Tu casilla']} /> : null}
      </View>
    );
  }

  if (task.type === 'grid-place' && response.type === 'grid-place') {
    const cells: Record<number, BoardCell> = {};
    const expectedCells: Record<number, BoardCell> = {};
    for (const [c, key] of Object.entries(task.expected)) {
      const cell = Number(c);
      expectedCells[cell] = { stimulus: lookup.get(key) };
      cells[cell] = {
        stimulus: response.placement[cell] ? lookup.get(response.placement[cell]) : undefined,
        state: response.placement[cell] === key ? 'correct' : response.placement[cell] ? 'wrong' : 'missed',
      };
    }
    for (const [c, key] of Object.entries(response.placement)) {
      if (!(Number(c) in task.expected)) cells[Number(c)] = { stimulus: lookup.get(key), state: 'wrong' };
    }
    return (
      <View style={{ gap: SPACE.md }}>
        <Row gap={SPACE.md} style={{ justifyContent: 'center', alignItems: 'flex-start' }}>
          <View style={{ alignItems: 'center', gap: 6 }}>
            <T variant="caption" tone="muted">
              Original
            </T>
            <GridBoard rows={task.rows} cols={task.cols} cells={expectedCells} maxWidth={160} compact />
          </View>
          <View style={{ alignItems: 'center', gap: 6 }}>
            <T variant="caption" tone="muted">
              Tu respuesta
            </T>
            <GridBoard rows={task.rows} cols={task.cols} cells={cells} maxWidth={160} compact />
          </View>
        </Row>
        <Legend
          entries={[
            ['correct', 'Correcto'],
            ['wrong', 'Incorrecto o sobrante'],
            ['omitted', 'Vacía (borde)'],
          ]}
        />
      </View>
    );
  }

  if (task.type === 'questions') {
    return (
      <View style={{ gap: SPACE.md }}>
        {task.questions.map((q, i) => {
          const it = evaluation.items[i];
          return (
            <View key={i} style={{ gap: 6 }}>
              <Row gap={SPACE.sm} style={{ alignItems: 'flex-start' }}>
                <StatusMark status={it.status} />
                <View style={{ flex: 1, gap: 4 }}>
                  <T variant="small" tone="muted">
                    {q.prompt}
                  </T>
                  {q.cue ? (
                    <Row gap={6}>
                      <T variant="small" tone="muted">
                        Elemento:
                      </T>
                      <Token value={q.cue.key} lookup={lookup} />
                    </Row>
                  ) : null}
                  <Row gap={6} style={{ flexWrap: 'wrap' }}>
                    <T variant="small" tone="muted">
                      Correcta:
                    </T>
                    <Token value={q.answerKey} lookup={lookup} />
                  </Row>
                  {it.status !== 'correct' ? (
                    <Row gap={6} style={{ flexWrap: 'wrap' }}>
                      <T variant="small" tone="muted">
                        Tu respuesta:
                      </T>
                      <Token value={it.given} lookup={lookup} />
                    </Row>
                  ) : null}
                </View>
              </Row>
            </View>
          );
        })}
      </View>
    );
  }

  if (task.type === 'probes') {
    const items = task.probes.map((p, i) => ({ ...evaluation.items[i], expected: p.stimulus.key, given: evaluation.items[i].given }));
    return (
      <View style={{ gap: 2 }}>
        {items.map((it, i) => (
          <View key={i} style={styles.itemRow}>
            <StatusMark status={it.status} />
            <View style={{ flex: 1 }}>
              <Token value={task.probes[i].stimulus.key} lookup={lookup} />
            </View>
            <T variant="small" tone="muted" style={{ flex: 1 }}>
              {task.probes[i].wasShown ? 'Aparecía' : 'No aparecía'} ·{' '}
              {evaluation.items[i].given === null ? 'sin respuesta' : evaluation.items[i].given === 'yes' ? 'dijiste sí' : 'dijiste no'}
            </T>
          </View>
        ))}
      </View>
    );
  }

  if (task.type === 'repeat-detect') {
    return (
      <View style={{ gap: SPACE.sm }}>
        <T variant="small" tone="muted">
          Repeticiones detectadas: {evaluation.correct} de {evaluation.total}. Pulsaciones en imágenes no repetidas: {evaluation.intrusions}.
        </T>
        <Row gap={6} style={{ flexWrap: 'wrap' }}>
          {exercise.steps.map((s, i) => {
            const isRepeat = task.repeatSteps.includes(i);
            const tapped = response.type === 'repeat-detect' && response.tappedSteps.includes(i);
            const status: ItemStatus | null = isRepeat ? (tapped ? 'correct' : 'omitted') : tapped ? 'intrusion' : null;
            return s.display.type === 'single' ? (
              <View key={i} style={{ alignItems: 'center', gap: 2, opacity: status ? 1 : 0.45 }}>
                <StimulusView stimulus={s.display.stimulus} size="sm" />
                {status ? <StatusMark status={status} /> : <View style={{ height: 22 }} />}
              </View>
            ) : null;
          })}
        </Row>
      </View>
    );
  }

  if (task.type === 'keypad' && response.type === 'keypad') {
    // Una tira por secuencia, evaluada por separado para alinear esperado y respuesta.
    return (
      <View style={{ gap: SPACE.lg }}>
        {task.expectedGroups.map((g, gi) => (
          <View key={gi} style={{ gap: SPACE.sm }}>
            {task.expectedGroups.length > 1 ? (
              <T variant="caption" tone="accent">
                {task.prompts[gi]}
              </T>
            ) : null}
            <SequenceStrip items={evaluateKeypad([g], [response.groups[gi] ?? ''], task.tokenized).items} />
          </View>
        ))}
      </View>
    );
  }

  const headers: [string, string] = task.type === 'set-select' || task.type === 'text-recall' ? ['Presentado', 'Recordado'] : ['Orden correcto', 'Tu orden'];
  return <ItemList items={evaluation.items} lookup={lookup} headers={headers} />;
}

/** Secuencia de dígitos/números: esperado arriba, respuesta abajo, con estado. */
/** En un elemento olvidado no se muestra respuesta: lo escrito en esa posición se cuenta aparte. */
function shownGiven(it: EvaluatedItem): string | null {
  return it.status === 'omitted' ? null : it.given;
}

function SequenceStrip({ items }: { items: EvaluatedItem[] }) {
  const t = useTheme();
  const color = useStatusColor();
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
      {items.map((it, i) => (
        <View
          key={i}
          style={[styles.seqCell, { borderColor: color(it.status), backgroundColor: t.surface }]}
          accessible
          accessibilityLabel={`Posición ${i + 1}: esperado ${it.expected ?? 'nada'}, respuesta ${shownGiven(it) ?? 'nada'}, ${STATUS_LABEL[it.status]}`}
        >
          <T variant="bodyStrong" tone={it.expected === null ? 'faint' : 'default'} style={{ fontFamily: 'SpaceGrotesk_700Bold', fontSize: 18 }}>
            {it.expected ?? '—'}
          </T>
          <View style={{ height: 1, alignSelf: 'stretch', backgroundColor: t.border }} />
          <T variant="small" style={{ color: color(it.status), fontFamily: 'SpaceGrotesk_600SemiBold' }}>
            {shownGiven(it) ?? '–'}
          </T>
        </View>
      ))}
    </View>
  );
}

function Legend({ entries }: { entries: Array<[ItemStatus, string]> }) {
  return (
    <Row gap={SPACE.md} style={{ flexWrap: 'wrap', justifyContent: 'center' }}>
      {entries.map(([s, label]) => (
        <Row key={label} gap={6}>
          <StatusMark status={s} />
          <T variant="small" tone="muted">
            {label}
          </T>
        </Row>
      ))}
    </Row>
  );
}

const styles = StyleSheet.create({
  mark: { width: 22, height: 22, borderRadius: 11, borderWidth: 1.5, alignItems: 'center', justifyContent: 'center' },
  itemRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACE.sm,
    paddingVertical: 8,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: 'transparent',
  },
  seqCell: { minWidth: 40, borderWidth: 1.5, borderRadius: RADIUS.sm, alignItems: 'center', paddingVertical: 4, paddingHorizontal: 6, gap: 2 },
});
