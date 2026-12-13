import type { Rng } from '../core/rng';
import type { ExerciseTypeId } from '../core/types';
import {
  customWindow,
  type Generator,
  type GeneratorContext,
  inOrder,
  numberStimulus,
  orderLabel,
  sequentialSteps,
  simultaneousDuration,
  singleStep,
} from './shared';

/** Dígitos aleatorios evitando repeticiones inmediatas (a menos que se pidan muchos). */
export function randomDigits(rng: Rng, count: number): string[] {
  const digits: string[] = [];
  for (let i = 0; i < count; i++) {
    let d = String(rng.int(0, 9));
    let guard = 0;
    while (digits.length && d === digits[digits.length - 1] && guard++ < 10) d = String(rng.int(0, 9));
    digits.push(d);
  }
  return digits;
}

/** Número aleatorio de `length` cifras (sin cero inicial salvo que sea de una cifra). */
export function randomNumber(rng: Rng, length: number): string {
  if (length <= 1) return String(rng.int(0, 9));
  let s = String(rng.int(1, 9));
  for (let i = 1; i < length; i++) s += String(rng.int(0, 9));
  return s;
}

function customTokens(ctx: GeneratorContext): string[] | null {
  const items = ctx.spec.options.customItems;
  if (!items || items.length === 0) return null;
  return customWindow(ctx.rng, items, ctx.params.itemCount);
}

const sequence: Generator = (ctx) => {
  const { params: p, rng, reverse } = ctx;
  const custom = customTokens(ctx);
  const tokens = custom ?? randomDigits(rng, p.itemCount);
  const tokenized = tokens.some((t) => t.length > 1);
  const stimuli = tokens.map(numberStimulus);
  const simultaneous = ctx.spec.options.presentationOrder === 'simultaneous';
  const steps = simultaneous
    ? singleStep({ type: 'row', stimuli }, simultaneousDuration(p, stimuli.length))
    : sequentialSteps(stimuli, p);
  const expected = inOrder(tokens, reverse);
  return {
    instructions: simultaneous
      ? `Memoriza los ${tokens.length} números que aparecerán a la vez.`
      : `Memoriza los ${tokens.length} números que aparecerán uno a uno.`,
    recallPrompt: `Escribe la secuencia ${orderLabel(reverse)}.`,
    steps,
    recall: { type: 'keypad', expectedGroups: [tokenized ? expected.join(' ') : expected.join('')], prompts: ['Secuencia'], tokenized },
  };
};

const randomNumbers: Generator = (ctx) => {
  const { params: p, rng, reverse } = ctx;
  const maxLen = 2 + Math.round(p.complexity * 3); // 2..5 cifras
  const count = Math.max(2, Math.round(p.itemCount / 2));
  const tokens = customTokens(ctx) ?? Array.from({ length: count }, () => randomNumber(rng, rng.int(1, maxLen)));
  const stimuli = tokens.map(numberStimulus);
  const steps = sequentialSteps(stimuli, p, Math.round(p.exposureMs * 1.4));
  return {
    instructions: `Aparecerán ${tokens.length} números de distinta longitud.`,
    recallPrompt: `Escribe cada número ${orderLabel(reverse)}, separándolos con la tecla «␣».`,
    steps,
    recall: { type: 'keypad', expectedGroups: [inOrder(tokens, reverse).join(' ')], prompts: ['Números'], tokenized: true },
  };
};

const blocks: Generator = (ctx) => {
  const { params: p, rng, reverse } = ctx;
  const blockSize = 2 + Math.round(p.complexity * 2); // 2..4
  const digits = randomDigits(rng, Math.max(blockSize * 2, p.itemCount));
  const groups: string[] = [];
  for (let i = 0; i < digits.length; i += blockSize) groups.push(digits.slice(i, i + blockSize).join(''));
  const steps = sequentialSteps(groups.map(numberStimulus), p, Math.round(p.exposureMs * blockSize * 0.8));
  return {
    instructions: `La secuencia de ${digits.length} dígitos aparecerá en ${groups.length} bloques.`,
    recallPrompt: `Escribe todos los dígitos seguidos ${orderLabel(reverse)}.`,
    steps,
    recall: { type: 'keypad', expectedGroups: [inOrder(digits, reverse).join('')], prompts: ['Secuencia completa'], tokenized: false },
  };
};

const LETTERS = ['A', 'B', 'C', 'D', 'E', 'F'];

const multi: Generator = (ctx) => {
  const { params: p, rng, reverse } = ctx;
  const k = Math.max(2, Math.min(4, p.simultaneous + 1));
  const len = Math.max(2, Math.round(p.itemCount / k) + 1);
  const seqs = Array.from({ length: k }, () => randomDigits(rng, len));
  const steps = seqs.map((digits, i) => ({
    display: { type: 'row' as const, stimuli: digits.map(numberStimulus), label: `Secuencia ${LETTERS[i]}` },
    durationMs: Math.round(p.exposureMs * len * 0.85),
    gapMs: Math.max(p.isiMs, 300),
  }));
  return {
    instructions: `Memoriza ${k} secuencias de ${len} dígitos. Cada una aparece con su letra.`,
    recallPrompt: `Escribe cada secuencia ${orderLabel(reverse)}.`,
    steps,
    recall: {
      type: 'keypad',
      expectedGroups: seqs.map((s) => inOrder(s, reverse).join('')),
      prompts: seqs.map((_, i) => `Secuencia ${LETTERS[i]}`),
      tokenized: false,
    },
  };
};

export const numberGenerators: Partial<Record<ExerciseTypeId, Generator>> = {
  'num-sequence': sequence,
  'num-reverse': (ctx) => sequence({ ...ctx, reverse: true }),
  'num-random': randomNumbers,
  'num-blocks': blocks,
  'num-multi': multi,
};
