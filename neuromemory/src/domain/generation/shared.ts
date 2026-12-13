import type { Rng } from '../core/rng';
import type {
  DifficultyParams,
  Display,
  Exercise,
  ExerciseSpec,
  PresentationStep,
  RecallOrder,
  RecallTask,
  SecondaryProbe,
  Stimulus,
} from '../core/types';
import { EXERCISE_TYPES } from '../catalog';

export interface GeneratorContext {
  spec: ExerciseSpec;
  params: DifficultyParams;
  rng: Rng;
  reverse: boolean;
}

export interface GeneratedParts {
  instructions: string;
  recallPrompt: string;
  steps: PresentationStep[];
  recall: RecallTask;
  /** Permite desactivar la tarea secundaria en ejercicios donde no tiene sentido. */
  allowSecondary?: boolean;
}

export type Generator = (ctx: GeneratorContext) => GeneratedParts;

export function sequentialSteps(stimuli: readonly Stimulus[], p: DifficultyParams, exposureMs = p.exposureMs): PresentationStep[] {
  return stimuli.map((stimulus) => ({ display: { type: 'single', stimulus }, durationMs: exposureMs, gapMs: p.isiMs }));
}

export function singleStep(display: Display, durationMs: number): PresentationStep[] {
  return [{ display, durationMs: Math.round(durationMs), gapMs: 0 }];
}

/** Duración de una presentación simultánea de `count` elementos. */
export function simultaneousDuration(p: DifficultyParams, count: number, factor = 0.75, min = 1200): number {
  return Math.max(min, Math.round((p.exposureMs * count * factor) / 10) * 10);
}

export function inOrder<T>(items: readonly T[], order: RecallOrder | boolean): T[] {
  const reverse = order === true || order === 'reverse';
  return reverse ? items.slice().reverse() : items.slice();
}

export function orderLabel(reverse: boolean): string {
  return reverse ? 'en orden inverso (del último al primero)' : 'en el mismo orden';
}

/** Lado de la cuadrícula necesario para `count` elementos con holgura. */
export function gridSideFor(count: number, slack = 1.6): number {
  const side = Math.ceil(Math.sqrt(Math.max(4, count * slack)));
  return Math.max(3, Math.min(7, side));
}

export function cellStimulus(index: number): Stimulus {
  return { kind: 'cell', key: `cell:${index}`, index };
}

export function numberStimulus(value: string): Stimulus {
  return { kind: 'number', key: `n:${value}`, value };
}

/** Secuencia (o ventana contigua) de una lista personalizada. */
export function customWindow(rng: Rng, items: readonly string[], count: number): string[] {
  if (items.length <= count) return items.slice();
  const start = rng.int(0, items.length - count);
  return items.slice(start, start + count);
}

/** Tarea secundaria: juicios rápidos de paridad o de sumas. */
export function makeSecondaryProbe(rng: Rng): SecondaryProbe {
  if (rng.chance(0.5)) {
    const n = rng.int(2, 99);
    const askEven = rng.chance(0.5);
    return { prompt: `¿${n} es ${askEven ? 'par' : 'impar'}?`, answer: askEven ? n % 2 === 0 : n % 2 === 1, windowMs: 1800 };
  }
  const a = rng.int(2, 9);
  const b = rng.int(2, 9);
  const truthful = rng.chance(0.5);
  const shown = truthful ? a + b : a + b + rng.pick([-2, -1, 1, 2]);
  return { prompt: `${a} + ${b} = ${shown}`, answer: truthful, windowMs: 1800 };
}

/** Intercala tareas secundarias cada dos pasos (al menos una). */
export function withSecondary(steps: PresentationStep[], rng: Rng): PresentationStep[] {
  if (steps.length === 0) return steps;
  const result = steps.map((s) => ({ ...s }));
  let added = 0;
  for (let i = 1; i < result.length; i += 2) {
    result[i].secondary = makeSecondaryProbe(rng);
    added++;
  }
  if (added === 0) result[result.length - 1].secondary = makeSecondaryProbe(rng);
  return result;
}

export function finalize(ctx: GeneratorContext, parts: GeneratedParts): Exercise {
  const info = EXERCISE_TYPES[ctx.spec.typeId];
  const steps =
    ctx.spec.options.multitask && info.supportsMultitask && parts.allowSecondary !== false
      ? withSecondary(parts.steps, ctx.rng.fork('secondary'))
      : parts.steps;
  return {
    spec: ctx.spec,
    category: info.category,
    title: info.title,
    instructions: parts.instructions,
    recallPrompt: parts.recallPrompt,
    steps,
    recall: parts.recall,
  };
}
