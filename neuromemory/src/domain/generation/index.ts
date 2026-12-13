import { createRng } from '../core/rng';
import { EXERCISE_TYPES } from '../catalog';
import type { Exercise, ExerciseOptions, ExerciseSpec, ExerciseTypeId } from '../core/types';
import { sanitizeParams } from '../difficulty/levels';
import { colorGenerators } from './colors';
import { imageGenerators } from './images';
import { numberGenerators } from './numbers';
import { finalize, type Generator } from './shared';
import { spatialGenerators } from './spatial';
import { wordGenerators } from './words';

export const GENERATORS: Record<ExerciseTypeId, Generator> = {
  ...numberGenerators,
  ...colorGenerators,
  ...imageGenerators,
  ...wordGenerators,
  ...spatialGenerators,
} as Record<ExerciseTypeId, Generator>;

export const DEFAULT_OPTIONS: ExerciseOptions = {
  recallOrder: 'forward',
  presentationOrder: 'sequential',
  pictogramGroups: [],
  wordRelation: 'unrelated',
  multitask: false,
  customItems: null,
  customListId: null,
};

export function withDefaultOptions(options: Partial<ExerciseOptions> = {}): ExerciseOptions {
  return { ...DEFAULT_OPTIONS, ...options };
}

/** Genera un ejercicio determinista a partir de su especificación. */
export function generateExercise(spec: ExerciseSpec): Exercise {
  const generator = GENERATORS[spec.typeId];
  if (!generator) throw new Error(`Tipo de ejercicio sin generador: ${spec.typeId}`);
  const info = EXERCISE_TYPES[spec.typeId];
  const params = sanitizeParams(spec.params);
  const options: ExerciseOptions = {
    ...spec.options,
    recallOrder: info.supportsReverse ? spec.options.recallOrder : 'forward',
    presentationOrder: info.supportsSimultaneous ? spec.options.presentationOrder : 'sequential',
    customItems: info.customListKind ? spec.options.customItems : null,
  };
  const normalized: ExerciseSpec = { ...spec, params, options };
  const ctx = {
    spec: normalized,
    params,
    rng: createRng(spec.seed),
    reverse: options.recallOrder === 'reverse' || spec.typeId === 'num-reverse',
  };
  return finalize(ctx, generator(ctx));
}

/** Duración total aproximada de la presentación (ms), sin la tarea secundaria. */
export function presentationDuration(exercise: Exercise): number {
  return exercise.steps.reduce((acc, s) => acc + s.durationMs + s.gapMs, 0);
}
