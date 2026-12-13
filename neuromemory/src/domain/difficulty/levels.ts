import type { CategoryId, DifficultyParams } from '../core/types';

export const MIN_LEVEL = 1;
export const MAX_LEVEL = 30;

/** Opciones de velocidad de exposición que ofrece la interfaz (ms). */
export const EXPOSURE_PRESETS_MS = [200, 500, 1000, 2000, 3000, 5000] as const;
export const MIN_EXPOSURE_MS = 150;
export const MAX_EXPOSURE_MS = 10000;

type Range = readonly [start: number, end: number];

/**
 * Curva de dificultad de una categoría: valor en el nivel 1 y en el nivel máximo.
 * Cantidades → interpolación lineal. Tiempos → interpolación geométrica
 * (cada nivel reduce el tiempo en el mismo porcentaje).
 */
export interface LevelCurve {
  itemCount: Range;
  exposureMs: Range;
  isiMs: Range;
  /** Segundos de respuesta por elemento (el límite total escala con la cantidad). */
  responseSecondsPerItem: Range;
  retentionDelayMs: Range;
  similarity: Range;
  simultaneous: Range;
  complexity: Range;
}

export const LEVEL_CURVES: Record<CategoryId, LevelCurve> = {
  numbers: {
    itemCount: [3, 16],
    exposureMs: [2000, 250],
    isiMs: [350, 120],
    responseSecondsPerItem: [4, 1.6],
    retentionDelayMs: [500, 3500],
    similarity: [0, 0.5],
    simultaneous: [1, 4],
    complexity: [0, 1],
  },
  colors: {
    itemCount: [3, 11],
    exposureMs: [2000, 350],
    isiMs: [350, 150],
    responseSecondsPerItem: [5, 2],
    retentionDelayMs: [500, 3000],
    similarity: [0.1, 0.95],
    simultaneous: [1, 3],
    complexity: [0, 1],
  },
  images: {
    itemCount: [3, 12],
    exposureMs: [2500, 400],
    isiMs: [400, 150],
    responseSecondsPerItem: [6, 2.5],
    retentionDelayMs: [500, 3500],
    similarity: [0.1, 0.95],
    simultaneous: [1, 3],
    complexity: [0, 1],
  },
  words: {
    itemCount: [4, 16],
    exposureMs: [2000, 500],
    isiMs: [350, 150],
    responseSecondsPerItem: [8, 4],
    retentionDelayMs: [500, 4000],
    similarity: [0.1, 0.9],
    simultaneous: [1, 3],
    complexity: [0, 1],
  },
  texts: {
    itemCount: [4, 14],
    exposureMs: [650, 220],
    isiMs: [300, 150],
    responseSecondsPerItem: [9, 4.5],
    retentionDelayMs: [500, 4000],
    similarity: [0.2, 0.9],
    simultaneous: [1, 2],
    complexity: [0, 1],
  },
  animalsObjects: {
    itemCount: [3, 10],
    exposureMs: [2500, 450],
    isiMs: [400, 150],
    responseSecondsPerItem: [7, 3],
    retentionDelayMs: [500, 3500],
    similarity: [0.1, 0.95],
    simultaneous: [1, 3],
    complexity: [0, 1],
  },
  spatial: {
    itemCount: [2, 10],
    exposureMs: [1200, 250],
    isiMs: [300, 100],
    responseSecondsPerItem: [5, 2],
    retentionDelayMs: [400, 3000],
    similarity: [0, 0.6],
    simultaneous: [1, 3],
    complexity: [0, 1],
  },
  mixed: {
    itemCount: [3, 9],
    exposureMs: [2200, 450],
    isiMs: [400, 150],
    responseSecondsPerItem: [8, 4],
    retentionDelayMs: [500, 3500],
    similarity: [0.1, 0.8],
    simultaneous: [1, 2],
    complexity: [0, 1],
  },
};

export function clampLevel(level: number): number {
  return Math.max(MIN_LEVEL, Math.min(MAX_LEVEL, Math.round(level)));
}

function progress(level: number): number {
  return (clampLevel(level) - MIN_LEVEL) / (MAX_LEVEL - MIN_LEVEL);
}

function lerp([a, b]: Range, p: number): number {
  return a + (b - a) * p;
}

function geo([a, b]: Range, p: number): number {
  return a * Math.pow(b / a, p);
}

/** Redondeo de tiempos a 10 ms (más legible y reproducible). */
function roundMs(ms: number): number {
  return Math.round(ms / 10) * 10;
}

export function clampExposure(ms: number): number {
  return Math.max(MIN_EXPOSURE_MS, Math.min(MAX_EXPOSURE_MS, roundMs(ms)));
}

/**
 * Parámetros de dificultad de un nivel. `speedFactor` (velocidad automática)
 * multiplica la exposición: < 1 más rápido, > 1 más lento.
 */
export function paramsForLevel(category: CategoryId, level: number, speedFactor = 1, curves: Record<CategoryId, LevelCurve> = LEVEL_CURVES): DifficultyParams {
  const c = curves[category];
  const p = progress(level);
  const itemCount = Math.round(lerp(c.itemCount, p));
  const perItem = lerp(c.responseSecondsPerItem, p);
  return {
    level: clampLevel(level),
    itemCount,
    exposureMs: clampExposure(geo(c.exposureMs, p) * speedFactor),
    isiMs: roundMs(geo(c.isiMs, p)),
    responseTimeLimitMs: roundMs(Math.max(8, itemCount * perItem + 4) * 1000),
    retentionDelayMs: roundMs(lerp(c.retentionDelayMs, p)),
    distractorSimilarity: round2(lerp(c.similarity, p)),
    simultaneous: Math.round(lerp(c.simultaneous, p)),
    complexity: round2(lerp(c.complexity, p)),
  };
}

function round2(x: number): number {
  return Math.round(x * 100) / 100;
}

/** Valida y acota parámetros definidos manualmente por el usuario. */
export function sanitizeParams(p: DifficultyParams): DifficultyParams {
  const finite = (x: number, fallback: number) => (Number.isFinite(x) ? x : fallback);
  return {
    level: clampLevel(finite(p.level, 1)),
    itemCount: Math.max(1, Math.min(40, Math.round(finite(p.itemCount, 5)))),
    exposureMs: clampExposure(finite(p.exposureMs, 1000)),
    isiMs: Math.max(0, Math.min(3000, roundMs(finite(p.isiMs, 250)))),
    responseTimeLimitMs: p.responseTimeLimitMs === null ? null : Math.max(3000, Math.min(600000, roundMs(finite(p.responseTimeLimitMs, 60000)))),
    retentionDelayMs: Math.max(0, Math.min(30000, roundMs(finite(p.retentionDelayMs, 500)))),
    distractorSimilarity: Math.max(0, Math.min(1, round2(finite(p.distractorSimilarity, 0.3)))),
    simultaneous: Math.max(1, Math.min(6, Math.round(finite(p.simultaneous, 1)))),
    complexity: Math.max(0, Math.min(1, round2(finite(p.complexity, 0.3)))),
  };
}
