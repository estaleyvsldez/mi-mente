import { CATEGORIES, EXERCISE_TYPES, typesOfCategory } from '../catalog';
import { createRng, hashString } from '../core/rng';
import type { CategoryId, DifficultyParams, ExerciseOptions, ExerciseSpec, ExerciseTypeId, ModeId } from '../core/types';
import { CATEGORY_IDS } from '../core/types';
import type { CategoryProgress } from '../difficulty/adaptive';
import { clampExposure, clampLevel, MAX_LEVEL, paramsForLevel, sanitizeParams } from '../difficulty/levels';
import { withDefaultOptions } from '../generation';

export type DifficultyChoice = { kind: 'adaptive' } | { kind: 'level'; level: number } | { kind: 'custom'; params: DifficultyParams };

export interface SessionConfig {
  mode: ModeId;
  /** Categoría elegida (null = varias categorías según el modo). */
  category: CategoryId | null;
  /** Ejercicio concreto (null = rotar entre los de la categoría). */
  typeId: ExerciseTypeId | null;
  /** Número de rondas (null = definido por el modo o por tiempo). */
  rounds: number | null;
  difficulty: DifficultyChoice;
  /** Ajuste automático de la velocidad de exposición. */
  autoSpeed: boolean;
  /** Exposición fija elegida por el usuario (ms), con nivel adaptativo o fijo. */
  exposureOverrideMs: number | null;
  /** Límite de respuesta elegido por el usuario: undefined = el del nivel, null = sin límite. */
  responseLimitOverrideMs?: number | null;
  options: Partial<ExerciseOptions>;
  /** Semilla base de la sesión. */
  seed: number;
  /** Fecha (AAAA-MM-DD) para el desafío diario. */
  dateKey?: string;
}

export interface RoundOutcome {
  category: CategoryId;
  typeId: ExerciseTypeId;
  level: number;
  accuracy: number;
}

export interface PlannerState {
  roundIndex: number;
  outcomes: RoundOutcome[];
  progress: Partial<Record<CategoryId, CategoryProgress>>;
  elapsedMs: number;
}

export interface PlannedRound {
  spec: ExerciseSpec;
  category: CategoryId;
  /** Texto de contexto (p.ej. «Nivel 6 · 2 vidas»). */
  label: string;
  /** ¿Debe actualizar el progreso adaptativo de la categoría? */
  adaptive: boolean;
}

export const MODE_DEFAULTS = {
  freeRounds: 5,
  dailyRounds: 5,
  progressiveLives: 3,
  progressivePassAccuracy: 0.8,
  progressiveMaxRounds: 40,
  timeAttackBudgetMs: 180_000,
  timeAttackResponseFactor: 0.6,
  enduranceRounds: 20,
  reverseRounds: 6,
  multitaskRounds: 6,
  mixedRounds: 8,
} as const;

/** Batería estandarizada (v1): parámetros fijos; el contenido cambia en cada intento. */
export const ASSESSMENT_BATTERY: ReadonlyArray<{ typeId: ExerciseTypeId; params: Omit<DifficultyParams, 'level'>; options?: Partial<ExerciseOptions> }> = [
  {
    typeId: 'num-sequence',
    params: {
      itemCount: 7,
      exposureMs: 1000,
      isiMs: 250,
      responseTimeLimitMs: 45000,
      retentionDelayMs: 1000,
      distractorSimilarity: 0,
      simultaneous: 1,
      complexity: 0,
    },
  },
  {
    typeId: 'num-reverse',
    params: {
      itemCount: 5,
      exposureMs: 1000,
      isiMs: 250,
      responseTimeLimitMs: 45000,
      retentionDelayMs: 1000,
      distractorSimilarity: 0,
      simultaneous: 1,
      complexity: 0,
    },
  },
  {
    typeId: 'col-sequence',
    params: {
      itemCount: 5,
      exposureMs: 1000,
      isiMs: 250,
      responseTimeLimitMs: 45000,
      retentionDelayMs: 1000,
      distractorSimilarity: 0.3,
      simultaneous: 1,
      complexity: 0,
    },
  },
  {
    typeId: 'img-recall',
    params: {
      itemCount: 8,
      exposureMs: 1200,
      isiMs: 250,
      responseTimeLimitMs: 60000,
      retentionDelayMs: 1000,
      distractorSimilarity: 0.5,
      simultaneous: 1,
      complexity: 0.3,
    },
    options: { pictogramGroups: ['animals', 'objects', 'fruits'] },
  },
  {
    typeId: 'word-free',
    params: {
      itemCount: 10,
      exposureMs: 1500,
      isiMs: 250,
      responseTimeLimitMs: 90000,
      retentionDelayMs: 1500,
      distractorSimilarity: 0.3,
      simultaneous: 1,
      complexity: 0.3,
    },
    options: { wordRelation: 'unrelated' },
  },
  {
    typeId: 'sp-sequence',
    params: {
      itemCount: 6,
      exposureMs: 800,
      isiMs: 200,
      responseTimeLimitMs: 45000,
      retentionDelayMs: 1000,
      distractorSimilarity: 0,
      simultaneous: 1,
      complexity: 0,
    },
  },
  {
    typeId: 'text-paragraph',
    params: {
      itemCount: 8,
      exposureMs: 450,
      isiMs: 200,
      responseTimeLimitMs: 90000,
      retentionDelayMs: 1500,
      distractorSimilarity: 0.5,
      simultaneous: 1,
      complexity: 0.5,
    },
  },
  {
    typeId: 'mix-sequence',
    params: {
      itemCount: 5,
      exposureMs: 1500,
      isiMs: 250,
      responseTimeLimitMs: 60000,
      retentionDelayMs: 1000,
      distractorSimilarity: 0.3,
      simultaneous: 1,
      complexity: 0,
    },
  },
];
export const ASSESSMENT_VERSION = 1;

const REVERSE_TYPES: ExerciseTypeId[] = Object.values(EXERCISE_TYPES)
  .filter((t) => t.supportsReverse || t.id === 'num-reverse')
  .map((t) => t.id);
const MULTITASK_TYPES: ExerciseTypeId[] = Object.values(EXERCISE_TYPES)
  .filter((t) => t.supportsMultitask)
  .map((t) => t.id);

function levelOf(state: PlannerState, category: CategoryId): number {
  return state.progress[category]?.level ?? 1;
}

function roundSeed(config: SessionConfig, index: number): number {
  return hashString(`${config.seed}:${index}`);
}

/** Total de rondas previsto (null = indefinido: contrarreloj o progresivo). */
export function plannedRoundCount(config: SessionConfig): number | null {
  switch (config.mode) {
    case 'free':
      return config.rounds ?? MODE_DEFAULTS.freeRounds;
    case 'daily':
      return MODE_DEFAULTS.dailyRounds;
    case 'endurance':
      return config.rounds ?? MODE_DEFAULTS.enduranceRounds;
    case 'reverse':
      return config.rounds ?? MODE_DEFAULTS.reverseRounds;
    case 'multitask':
      return config.rounds ?? MODE_DEFAULTS.multitaskRounds;
    case 'mixed':
      return config.rounds ?? MODE_DEFAULTS.mixedRounds;
    case 'assessment':
      return ASSESSMENT_BATTERY.length;
    case 'progressive':
    case 'timeAttack':
      return null;
  }
}

/** Vidas restantes del modo progresivo. */
export function livesLeft(state: PlannerState): number {
  const failures = state.outcomes.filter((o) => o.accuracy < MODE_DEFAULTS.progressivePassAccuracy).length;
  return Math.max(0, MODE_DEFAULTS.progressiveLives - failures);
}

/** Nivel actual del modo progresivo: sube con cada ronda superada. */
export function progressiveLevel(config: SessionConfig, state: PlannerState, category: CategoryId): number {
  const start =
    config.difficulty.kind === 'level'
      ? config.difficulty.level
      : config.difficulty.kind === 'custom'
        ? config.difficulty.params.level
        : levelOf(state, category);
  const passed = state.outcomes.filter((o) => o.accuracy >= MODE_DEFAULTS.progressivePassAccuracy).length;
  return clampLevel(start + passed);
}

/** Plan diario: 5 combinaciones (categoría, ejercicio) deterministas para la fecha. */
export function dailyPlan(dateKey: string): Array<{ category: CategoryId; typeId: ExerciseTypeId }> {
  const rng = createRng(`daily:${dateKey}`);
  const categories = rng.sample(CATEGORY_IDS, MODE_DEFAULTS.dailyRounds);
  return categories.map((category) => ({ category, typeId: rng.pick(typesOfCategory(category)).id }));
}

function pickType(config: SessionConfig, category: CategoryId, index: number, allowed?: ExerciseTypeId[]): ExerciseTypeId {
  if (config.typeId && EXERCISE_TYPES[config.typeId].category === category && (!allowed || allowed.includes(config.typeId))) {
    return config.typeId;
  }
  const candidates = typesOfCategory(category)
    .map((t) => t.id)
    .filter((id) => !allowed || allowed.includes(id));
  const rng = createRng(roundSeed(config, index) ^ 0x5bd1e995);
  return rng.pick(candidates.length ? candidates : typesOfCategory(category).map((t) => t.id));
}

function paramsFor(config: SessionConfig, state: PlannerState, category: CategoryId, levelOverride?: number): DifficultyParams {
  let params: DifficultyParams;
  if (config.difficulty.kind === 'custom' && levelOverride === undefined) {
    params = sanitizeParams(config.difficulty.params);
  } else {
    const level = levelOverride ?? (config.difficulty.kind === 'level' ? config.difficulty.level : levelOf(state, category));
    const speed = config.autoSpeed ? (state.progress[category]?.speedFactor ?? 1) : 1;
    params = paramsForLevel(category, level, speed);
  }
  if (config.exposureOverrideMs) params = { ...params, exposureMs: clampExposure(config.exposureOverrideMs) };
  if (config.responseLimitOverrideMs !== undefined) params = { ...params, responseTimeLimitMs: config.responseLimitOverrideMs };
  return params;
}

function spec(config: SessionConfig, index: number, typeId: ExerciseTypeId, params: DifficultyParams, extra: Partial<ExerciseOptions> = {}): ExerciseSpec {
  const info = EXERCISE_TYPES[typeId];
  const options = withDefaultOptions({ ...config.options, ...extra });
  if (info.usesPictograms && options.pictogramGroups.length === 0) options.pictogramGroups = info.defaultPictograms ?? ['animals'];
  return { typeId, params, options, seed: roundSeed(config, index) };
}

/**
 * Decide la siguiente ronda de una sesión, o `null` si la sesión ha terminado.
 * Es una función pura: con la misma configuración y estado devuelve lo mismo.
 */
export function planNextRound(config: SessionConfig, state: PlannerState): PlannedRound | null {
  const i = state.roundIndex;
  const total = plannedRoundCount(config);
  if (total !== null && i >= total) return null;
  const rotating = (): CategoryId => config.category ?? createRng(roundSeed(config, i) ^ 0x2c1b3c6d).pick(CATEGORY_IDS);

  switch (config.mode) {
    case 'free': {
      const category = config.category ?? (config.typeId ? EXERCISE_TYPES[config.typeId].category : 'numbers');
      const typeId = pickType(config, category, i);
      const params = paramsFor(config, state, category);
      const custom = !!config.options.customItems?.length;
      return {
        spec: spec(config, i, typeId, params),
        category,
        label: config.difficulty.kind === 'custom' ? 'Dificultad personalizada' : `Nivel ${params.level}`,
        adaptive: config.difficulty.kind === 'adaptive' && !custom && !config.exposureOverrideMs,
      };
    }
    case 'daily': {
      const plan = dailyPlan(config.dateKey ?? '1970-01-01');
      const { category, typeId } = plan[i];
      const params = paramsFor({ ...config, difficulty: { kind: 'adaptive' }, exposureOverrideMs: null }, state, category);
      return {
        spec: spec(config, i, typeId, params, { customItems: null, customListId: null }),
        category,
        label: `Desafío ${i + 1} de ${plan.length} · Nivel ${params.level}`,
        adaptive: true,
      };
    }
    case 'progressive': {
      if (i >= MODE_DEFAULTS.progressiveMaxRounds || livesLeft(state) === 0) return null;
      const category = config.category ?? 'numbers';
      const level = progressiveLevel(config, state, category);
      if (
        state.outcomes.length &&
        state.outcomes[state.outcomes.length - 1].level >= MAX_LEVEL &&
        state.outcomes[state.outcomes.length - 1].accuracy >= MODE_DEFAULTS.progressivePassAccuracy
      )
        return null;
      const typeId = pickType(config, category, i);
      const params = paramsFor(config, state, category, level);
      const lives = livesLeft(state);
      return { spec: spec(config, i, typeId, params), category, label: `Nivel ${level} · ${lives} ${lives === 1 ? 'vida' : 'vidas'}`, adaptive: false };
    }
    case 'timeAttack': {
      if (state.elapsedMs >= MODE_DEFAULTS.timeAttackBudgetMs) return null;
      const category = rotating();
      const typeId = pickType(
        config,
        category,
        i,
        MULTITASK_TYPES.filter((t) => t !== 'text-paragraph'),
      );
      const base = paramsFor(config, state, category);
      const limit = Math.max(5000, Math.round(((base.responseTimeLimitMs ?? 30000) * MODE_DEFAULTS.timeAttackResponseFactor) / 10) * 10);
      const params = { ...base, responseTimeLimitMs: limit, retentionDelayMs: Math.min(base.retentionDelayMs, 800) };
      const left = Math.max(0, Math.ceil((MODE_DEFAULTS.timeAttackBudgetMs - state.elapsedMs) / 1000));
      return {
        spec: spec(config, i, typeId, params),
        category,
        label: `Quedan ${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`,
        adaptive: false,
      };
    }
    case 'endurance': {
      const category = rotating();
      const typeId = pickType(config, category, i);
      const params = paramsFor(config, state, category);
      return {
        spec: spec(config, i, typeId, params),
        category,
        label: `Ronda ${i + 1} de ${total} · Nivel ${params.level}`,
        adaptive: config.difficulty.kind === 'adaptive',
      };
    }
    case 'reverse': {
      const category =
        config.category && typesOfCategory(config.category).some((t) => REVERSE_TYPES.includes(t.id))
          ? config.category
          : createRng(roundSeed(config, i)).pick(['numbers', 'colors', 'images', 'words', 'animalsObjects', 'spatial', 'mixed'] as CategoryId[]);
      const typeId = pickType(config, category, i, REVERSE_TYPES);
      const params = paramsFor(config, state, category);
      return { spec: spec(config, i, typeId, params, { recallOrder: 'reverse' }), category, label: `Inversa · Nivel ${params.level}`, adaptive: false };
    }
    case 'multitask': {
      const category = config.category ?? rotating();
      const typeId = pickType(config, category, i, MULTITASK_TYPES);
      const params = paramsFor(config, state, category);
      return { spec: spec(config, i, typeId, params, { multitask: true }), category, label: `Multitarea · Nivel ${params.level}`, adaptive: false };
    }
    case 'mixed': {
      // Alterna: rondas pares de una categoría aleatoria, impares de memoria mixta.
      const category: CategoryId = i % 2 === 1 ? 'mixed' : createRng(roundSeed(config, i)).pick(CATEGORY_IDS.filter((c) => c !== 'mixed'));
      const typeId = pickType({ ...config, typeId: null }, category, i);
      const params = paramsFor(config, state, category);
      return {
        spec: spec(config, i, typeId, params),
        category,
        label: `${CATEGORIES[category].title} · Nivel ${params.level}`,
        adaptive: config.difficulty.kind === 'adaptive',
      };
    }
    case 'assessment': {
      const test = ASSESSMENT_BATTERY[i];
      const category = EXERCISE_TYPES[test.typeId].category;
      return {
        spec: {
          typeId: test.typeId,
          params: { ...test.params, level: 1 },
          options: withDefaultOptions(test.options ?? {}),
          seed: roundSeed(config, i),
        },
        category,
        label: `Prueba ${i + 1} de ${ASSESSMENT_BATTERY.length}`,
        adaptive: false,
      };
    }
  }
}

/** Índice de la evaluación: media de precisión de la batería × 100 (0–100). */
export function assessmentIndex(accuracies: readonly number[]): number {
  if (accuracies.length === 0) return 0;
  return Math.round((accuracies.reduce((a, b) => a + b, 0) / accuracies.length) * 100);
}

/** Fatiga en resistencia: diferencia de precisión entre la primera y la segunda mitad. */
export function enduranceTrend(accuracies: readonly number[]): { firstHalf: number; secondHalf: number; delta: number } | null {
  if (accuracies.length < 4) return null;
  const mid = Math.floor(accuracies.length / 2);
  const avg = (xs: readonly number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;
  const firstHalf = avg(accuracies.slice(0, mid));
  const secondHalf = avg(accuracies.slice(mid));
  return { firstHalf, secondHalf, delta: secondHalf - firstHalf };
}
