import type { ExerciseTypeId, Question, Stimulus } from '../core/types';
import { colorStimulus, COLORS, pickColorDistractors, pickColors, type ColorDef } from '../content/colors';
import {
  type Generator,
  gridSideFor,
  inOrder,
  orderLabel,
  sequentialSteps,
  simultaneousDuration,
  singleStep,
} from './shared';

const sequence: Generator = ({ params: p, rng, reverse }) => {
  const allowRepeats = p.complexity >= 0.5;
  const paletteSize = Math.min(12, Math.max(4, Math.ceil(p.itemCount * 0.8) + 2));
  const base = pickColors(rng, Math.min(paletteSize, allowRepeats ? Math.max(3, Math.ceil(p.itemCount * 0.6)) : p.itemCount), p.distractorSimilarity);
  const seq: ColorDef[] = [];
  if (allowRepeats) {
    for (let i = 0; i < p.itemCount; i++) {
      let c = rng.pick(base);
      let guard = 0;
      while (seq.length && c.id === seq[seq.length - 1].id && guard++ < 10) c = rng.pick(base);
      seq.push(c);
    }
  } else {
    seq.push(...base.slice(0, p.itemCount));
  }
  const used = [...new Map(seq.map((c) => [c.id, c])).values()];
  const distractors = pickColorDistractors(rng, used, Math.max(0, paletteSize - used.length), p.distractorSimilarity);
  const palette = rng.shuffle([...used, ...distractors]).map(colorStimulus);
  return {
    instructions: `Memoriza la secuencia de ${seq.length} colores.`,
    recallPrompt: `Toca los colores ${orderLabel(reverse)}.`,
    steps: sequentialSteps(seq.map(colorStimulus), p),
    recall: { type: 'ordered-pick', options: palette, expectedKeys: inOrder(seq, reverse).map((c) => colorStimulus(c).key), allowRepeats: true },
  };
};

const recognition: Generator = ({ spec, params: p, rng }) => {
  const targets = pickColors(rng, Math.min(p.itemCount, 12), p.distractorSimilarity);
  const distractors = pickColorDistractors(rng, targets, Math.min(targets.length + 2, COLORS.length - targets.length), p.distractorSimilarity);
  const stimuli = targets.map(colorStimulus);
  const simultaneous = spec.options.presentationOrder === 'simultaneous';
  return {
    instructions: `Memoriza ${targets.length} colores. Después tendrás que encontrarlos entre tonos parecidos.`,
    recallPrompt: 'Selecciona todos los colores que viste.',
    steps: simultaneous
      ? singleStep({ type: 'row', stimuli }, simultaneousDuration(p, stimuli.length))
      : sequentialSteps(stimuli, p),
    recall: {
      type: 'set-select',
      options: rng.shuffle([...targets, ...distractors]).map(colorStimulus),
      expectedKeys: stimuli.map((s) => s.key),
      prompt: 'Colores vistos',
    },
  };
};

const pattern: Generator = ({ params: p, rng }) => {
  const side = gridSideFor(p.itemCount, 1.8);
  const cellsCount = side * side;
  const filled = Math.min(p.itemCount, cellsCount - 1);
  const paletteSize = Math.min(filled, 2 + p.simultaneous);
  const palette = pickColors(rng, Math.max(2, paletteSize), p.distractorSimilarity * 0.6);
  const cells = rng.sample(
    Array.from({ length: cellsCount }, (_, i) => i),
    filled,
  );
  const expected: Record<number, string> = {};
  const display = Array.from({ length: cellsCount }, (_, index) => ({ index }) as { index: number; stimulus?: Stimulus });
  for (const cell of cells) {
    const c = colorStimulus(rng.pick(palette));
    expected[cell] = c.key;
    display[cell].stimulus = c;
  }
  return {
    instructions: `Memoriza la posición y el color de ${filled} casillas.`,
    recallPrompt: 'Elige un color y toca las casillas para reproducir el patrón.',
    steps: singleStep({ type: 'grid', rows: side, cols: side, cells: display }, simultaneousDuration(p, filled, 0.7, 1500)),
    recall: { type: 'grid-place', rows: side, cols: side, palette: palette.map(colorStimulus), expected },
  };
};

const combos: Generator = ({ params: p, rng }) => {
  const pairCount = Math.max(2, Math.min(8, Math.round(p.itemCount * 0.6)));
  const colors = pickColors(rng, pairCount * 2, p.distractorSimilarity * 0.7);
  const pairs = Array.from({ length: pairCount }, (_, i) => [colors[2 * i], colors[2 * i + 1]] as const);
  const steps = pairs.map(([a, b]) => ({
    display: { type: 'row' as const, stimuli: [colorStimulus(a), colorStimulus(b)] },
    durationMs: Math.round(p.exposureMs * 1.5),
    gapMs: p.isiMs,
  }));
  const questions: Question[] = rng.shuffle(pairs).map(([a, b]) => {
    const others = pairs.filter(([, y]) => y.id !== b.id).map(([, y]) => y);
    const wrong = rng.sample(others, Math.min(3, others.length));
    if (wrong.length < 3) wrong.push(...pickColorDistractors(rng, [a, b, ...wrong], 3 - wrong.length, p.distractorSimilarity));
    return {
      prompt: '¿Qué color acompañaba a este?',
      cue: colorStimulus(a),
      options: rng.shuffle([b, ...wrong]).map(colorStimulus),
      answerKey: colorStimulus(b).key,
    };
  });
  return {
    instructions: `Verás ${pairCount} parejas de colores. Recuerda qué colores iban juntos.`,
    recallPrompt: 'Para cada color, elige su pareja.',
    steps,
    recall: { type: 'questions', questions },
  };
};

export const colorGenerators: Partial<Record<ExerciseTypeId, Generator>> = {
  'col-sequence': sequence,
  'col-recognition': recognition,
  'col-pattern': pattern,
  'col-combos': combos,
};
