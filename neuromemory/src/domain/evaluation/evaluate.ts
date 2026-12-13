import type {
  DifficultyParams,
  EvaluatedItem,
  Evaluation,
  Exercise,
  PresentationStep,
  RecallResponse,
  RecallTask,
  SecondaryResult,
} from '../core/types';
import { normalizeWord, wordsMatch } from '../content/words';

function build(items: EvaluatedItem[], total: number, denominator: number, credit: number): Evaluation {
  const count = (s: EvaluatedItem['status']) => items.filter((i) => i.status === s).length;
  const misplaced = count('misplaced');
  const omitted = count('omitted');
  const intrusions = count('intrusion');
  const wrong = count('wrong');
  return {
    accuracy: denominator > 0 ? Math.max(0, Math.min(1, credit / denominator)) : 0,
    total,
    correct: count('correct'),
    misplaced,
    omitted,
    intrusions,
    wrong,
    errors: misplaced + omitted + intrusions + wrong,
    items,
  };
}

/**
 * Recuerdo ordenado.
 * - correct: elemento correcto en su posición.
 * - misplaced: el elemento esperado aparece en la respuesta, pero en otra posición.
 * - omitted: el elemento esperado no aparece.
 * - intrusion: elemento dado que no corresponde a ningún esperado.
 * Precisión = (correctos + 0,5·mal colocados) / max(esperados, dados).
 */
export function evaluateSequence(expected: readonly string[], given: readonly string[]): Evaluation {
  const isCorrect = expected.map((e, i) => given[i] === e);
  // Multiconjunto de respuestas no acertadas, para detectar elementos desplazados.
  const leftover = new Map<string, number>();
  given.forEach((g, i) => {
    if (!isCorrect[i]) leftover.set(g, (leftover.get(g) ?? 0) + 1);
  });
  const items: EvaluatedItem[] = expected.map((e, i) => {
    if (isCorrect[i]) return { position: i, expected: e, given: given[i], status: 'correct' };
    const available = leftover.get(e) ?? 0;
    if (available > 0) {
      leftover.set(e, available - 1);
      return { position: i, expected: e, given: given[i] ?? null, status: 'misplaced' };
    }
    return { position: i, expected: e, given: given[i] ?? null, status: 'omitted' };
  });
  // Lo que sobra en `leftover` son intrusiones.
  let pos = expected.length;
  for (const [g, n] of leftover) {
    for (let k = 0; k < n; k++) items.push({ position: pos++, expected: null, given: g, status: 'intrusion' });
  }
  const correct = isCorrect.filter(Boolean).length;
  const misplaced = items.filter((i) => i.status === 'misplaced').length;
  return build(items, expected.length, Math.max(expected.length, given.length), correct + 0.5 * misplaced);
}

/**
 * Recuerdo/reconocimiento sin orden.
 * Precisión = aciertos / (esperados + falsas alarmas).
 */
export function evaluateSet(expected: readonly string[], given: readonly string[]): Evaluation {
  const exp = [...new Set(expected)];
  const giv = [...new Set(given)];
  const givenSet = new Set(giv);
  const expectedSet = new Set(exp);
  const items: EvaluatedItem[] = exp.map((e, i) => ({
    position: i,
    expected: e,
    given: givenSet.has(e) ? e : null,
    status: givenSet.has(e) ? 'correct' : 'omitted',
  }));
  giv
    .filter((g) => !expectedSet.has(g))
    .forEach((g, k) => items.push({ position: exp.length + k, expected: null, given: g, status: 'intrusion' }));
  const hits = items.filter((i) => i.status === 'correct').length;
  const fa = items.filter((i) => i.status === 'intrusion').length;
  return build(items, exp.length, exp.length + fa, hits);
}

/** Recuerdo libre escrito: tolera mayúsculas, tildes y una errata en palabras largas. */
export function evaluateFreeWords(expected: readonly string[], given: readonly string[]): Evaluation {
  const remaining = expected.map((e, i) => ({ e, i }));
  const matched = new Map<number, string>();
  const intrusions: string[] = [];
  const seen = new Set<string>();
  for (const raw of given) {
    const g = raw.trim();
    const norm = normalizeWord(g);
    if (!norm || seen.has(norm)) continue;
    seen.add(norm);
    // Primero coincidencia exacta, después con tolerancia.
    let idx = remaining.findIndex((r) => normalizeWord(r.e) === norm);
    if (idx < 0) idx = remaining.findIndex((r) => wordsMatch(g, r.e));
    if (idx >= 0) {
      matched.set(remaining[idx].i, g);
      remaining.splice(idx, 1);
    } else {
      intrusions.push(g);
    }
  }
  const items: EvaluatedItem[] = expected.map((e, i) => ({
    position: i,
    expected: e,
    given: matched.get(i) ?? null,
    status: matched.has(i) ? 'correct' : 'omitted',
  }));
  intrusions.forEach((g, k) => items.push({ position: expected.length + k, expected: null, given: g, status: 'intrusion' }));
  return build(items, expected.length, expected.length + intrusions.length, matched.size);
}

/** Preguntas con respuesta única (opción múltiple o sí/no). */
export function evaluateAnswers(expected: readonly string[], given: ReadonlyArray<string | null>): Evaluation {
  const items: EvaluatedItem[] = expected.map((e, i) => {
    const g = given[i] ?? null;
    return { position: i, expected: e, given: g, status: g === null ? 'omitted' : g === e ? 'correct' : 'wrong' };
  });
  const correct = items.filter((i) => i.status === 'correct').length;
  return build(items, expected.length, expected.length, correct);
}

/** Colocación en cuadrícula: celda → elemento. */
export function evaluatePlacement(expected: Record<number, string>, placement: Record<number, string>): Evaluation {
  const cells = Object.keys(expected)
    .map(Number)
    .sort((a, b) => a - b);
  const placedValues = Object.entries(placement);
  const items: EvaluatedItem[] = cells.map((cell) => {
    const e = expected[cell];
    const g = placement[cell] ?? null;
    if (g === e) return { position: cell, expected: e, given: g, status: 'correct' };
    const elsewhere = placedValues.some(([c, v]) => v === e && expected[Number(c)] !== v);
    if (elsewhere) return { position: cell, expected: e, given: g, status: 'misplaced' };
    return { position: cell, expected: e, given: g, status: g === null ? 'omitted' : 'wrong' };
  });
  for (const [c, v] of placedValues) {
    const cell = Number(c);
    if (!(cell in expected)) items.push({ position: cell, expected: null, given: v, status: 'intrusion' });
  }
  const correct = items.filter((i) => i.status === 'correct').length;
  const intrusions = items.filter((i) => i.status === 'intrusion').length;
  return build(items, cells.length, cells.length + intrusions, correct);
}

function tokensOf(s: string, tokenized: boolean): string[] {
  const clean = s.trim();
  if (!clean) return [];
  return tokenized ? clean.split(/\s+/) : clean.replace(/\s+/g, '').split('');
}

/** Secuencias numéricas (una o varias). */
export function evaluateKeypad(expectedGroups: readonly string[], givenGroups: readonly string[], tokenized: boolean): Evaluation {
  const parts = expectedGroups.map((e, g) => evaluateSequence(tokensOf(e, tokenized), tokensOf(givenGroups[g] ?? '', tokenized)));
  if (parts.length === 1) return parts[0];
  const items: EvaluatedItem[] = [];
  let offset = 0;
  for (const part of parts) {
    for (const it of part.items) items.push({ ...it, position: offset + it.position });
    offset += part.items.length;
  }
  const total = parts.reduce((a, p) => a + p.total, 0);
  // Media ponderada por longitud de cada secuencia.
  const credit = parts.reduce((a, p) => a + p.accuracy * p.total, 0);
  return build(items, total, total, credit);
}

export function evaluateRepeats(repeatSteps: readonly number[], tapped: readonly number[]): Evaluation {
  return evaluateSet(
    repeatSteps.map(String),
    tapped.map(String),
  );
}

export function evaluateRecall(task: RecallTask, response: RecallResponse): Evaluation {
  if (task.type !== response.type) throw new Error(`Respuesta ${response.type} para tarea ${task.type}`);
  switch (task.type) {
    case 'keypad':
      return evaluateKeypad(task.expectedGroups, (response as Extract<RecallResponse, { type: 'keypad' }>).groups, task.tokenized);
    case 'ordered-pick':
      return evaluateSequence(task.expectedKeys, (response as Extract<RecallResponse, { type: 'ordered-pick' }>).keys);
    case 'set-select':
      return evaluateSet(task.expectedKeys, (response as Extract<RecallResponse, { type: 'set-select' }>).keys);
    case 'grid': {
      const cells = (response as Extract<RecallResponse, { type: 'grid' }>).cells.map(String);
      const expected = task.expectedCells.map(String);
      return task.ordered ? evaluateSequence(expected, cells) : evaluateSet(expected, cells);
    }
    case 'grid-place':
      return evaluatePlacement(task.expected, (response as Extract<RecallResponse, { type: 'grid-place' }>).placement);
    case 'probes': {
      const answers = (response as Extract<RecallResponse, { type: 'probes' }>).answers;
      return evaluateAnswers(
        task.probes.map((p) => (p.wasShown ? 'yes' : 'no')),
        task.probes.map((_, i) => (answers[i] === null || answers[i] === undefined ? null : answers[i] ? 'yes' : 'no')),
      );
    }
    case 'text-recall': {
      const words = (response as Extract<RecallResponse, { type: 'text-recall' }>).words;
      return task.ordered
        ? evaluateSequence(task.expectedWords.map(normalizeWord), words.map(normalizeWord).filter(Boolean))
        : evaluateFreeWords(task.expectedWords, words);
    }
    case 'questions':
      return evaluateAnswers(
        task.questions.map((q) => q.answerKey),
        (response as Extract<RecallResponse, { type: 'questions' }>).answers,
      );
    case 'repeat-detect':
      return evaluateRepeats(task.repeatSteps, (response as Extract<RecallResponse, { type: 'repeat-detect' }>).tappedSteps);
  }
}

/** Tarea secundaria del modo multitarea: `answers[i]` corresponde al i-ésimo paso con tarea. */
export function evaluateSecondary(steps: readonly PresentationStep[], answers: ReadonlyArray<boolean | null>): SecondaryResult | null {
  const probes = steps.filter((s) => s.secondary).map((s) => s.secondary!);
  if (probes.length === 0) return null;
  let correct = 0;
  let missed = 0;
  probes.forEach((p, i) => {
    const a = answers[i];
    if (a === null || a === undefined) missed++;
    else if (a === p.answer) correct++;
  });
  return { total: probes.length, correct, missed, accuracy: correct / probes.length };
}

/**
 * Puntuación de una ronda (no es una medida clínica): premia la carga
 * (cantidad y nivel), la velocidad de exposición y, sobre todo, la precisión.
 */
export function scoreRound(params: DifficultyParams, accuracy: number, secondary: SecondaryResult | null): number {
  const load = params.itemCount * (1 + (params.level - 1) * 0.06);
  const speed = Math.max(0.7, Math.min(2, Math.pow(1000 / params.exposureMs, 0.35)));
  const multitask = secondary ? 1 + 0.25 * secondary.accuracy : 1;
  return Math.round(10 * load * speed * Math.pow(Math.max(0, accuracy), 1.5) * multitask);
}

export function emptyResponse(exercise: Exercise): RecallResponse {
  const task = exercise.recall;
  switch (task.type) {
    case 'keypad':
      return { type: 'keypad', groups: task.expectedGroups.map(() => '') };
    case 'ordered-pick':
      return { type: 'ordered-pick', keys: [] };
    case 'set-select':
      return { type: 'set-select', keys: [] };
    case 'grid':
      return { type: 'grid', cells: [] };
    case 'grid-place':
      return { type: 'grid-place', placement: {} };
    case 'probes':
      return { type: 'probes', answers: task.probes.map(() => null) };
    case 'text-recall':
      return { type: 'text-recall', words: [] };
    case 'questions':
      return { type: 'questions', answers: task.questions.map(() => null) };
    case 'repeat-detect':
      return { type: 'repeat-detect', tappedSteps: [] };
  }
}
