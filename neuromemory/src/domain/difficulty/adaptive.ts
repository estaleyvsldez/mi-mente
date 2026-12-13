import type { CategoryId } from '../core/types';
import { clampLevel, MAX_LEVEL, MIN_LEVEL } from './levels';

/**
 * Motor de dificultad adaptativa.
 *
 * - Cada categoría tiene su propio progreso (nivel + factor de velocidad).
 * - El NIVEL depende de la precisión y su consistencia en varias rondas del mismo
 *   nivel; nunca de completar una actividad.
 * - La VELOCIDAD DE RESPUESTA solo puede frenar un ascenso (no lo provoca ni causa
 *   descensos): así no se confunde rapidez con precisión.
 * - La VELOCIDAD DE EXPOSICIÓN automática es un ajuste independiente (escalera
 *   1-arriba/1-abajo sobre la precisión de la última ronda).
 * - Toda decisión devuelve razones legibles para mostrarlas al usuario.
 */

export interface RecentResult {
  level: number;
  accuracy: number;
  responseTimeMs: number;
  responseLimitMs: number | null;
  itemCount: number;
  timedOut: boolean;
  at: number;
}

export interface CategoryProgress {
  category: CategoryId;
  level: number;
  maxLevel: number;
  /** Multiplicador de exposición de la velocidad automática (1 = por defecto). */
  speedFactor: number;
  /** Rondas recientes (más reciente al final). */
  recent: RecentResult[];
  updatedAt: number;
}

export interface AdaptiveRules {
  /** Rondas del mismo nivel necesarias para valorar un ascenso. */
  windowSize: number;
  promoteMeanAccuracy: number;
  promoteMinAccuracy: number;
  /** Desviación típica máxima de la precisión para considerarla consistente. */
  maxStdDev: number;
  /** Media de las últimas `demoteWindow` rondas por debajo de esto → bajar. */
  demoteMeanAccuracy: number;
  demoteWindow: number;
  /** Una sola ronda por debajo de esto → bajar inmediatamente. */
  demoteSingleAccuracy: number;
  /** Fracción del tiempo límite a partir de la cual la respuesta se considera lenta. */
  slowResponseRatio: number;
  /** Segundos por elemento considerados lentos cuando no hay límite. */
  slowSecondsPerItem: number;
  /** Escalera de velocidad automática. */
  speedUpAccuracy: number;
  slowDownAccuracy: number;
  speedStepDown: number;
  speedStepUp: number;
  minSpeedFactor: number;
  maxSpeedFactor: number;
  /** Rondas guardadas en `recent`. */
  historySize: number;
}

export const DEFAULT_RULES: AdaptiveRules = {
  windowSize: 3,
  promoteMeanAccuracy: 0.85,
  promoteMinAccuracy: 0.7,
  maxStdDev: 0.12,
  demoteMeanAccuracy: 0.55,
  demoteWindow: 2,
  demoteSingleAccuracy: 0.3,
  slowResponseRatio: 0.85,
  slowSecondsPerItem: 5,
  speedUpAccuracy: 0.9,
  slowDownAccuracy: 0.6,
  speedStepDown: 0.9,
  speedStepUp: 1.12,
  minSpeedFactor: 0.5,
  maxSpeedFactor: 1.8,
  historySize: 12,
};

export type AdaptiveAction = 'promote' | 'hold' | 'demote';

export interface AdaptiveDecision {
  action: AdaptiveAction;
  previousLevel: number;
  nextLevel: number;
  previousSpeedFactor: number;
  nextSpeedFactor: number;
  /** Explicación de la decisión de nivel. */
  reasons: string[];
  /** Explicación del ajuste de velocidad automática (si se aplicó). */
  speedReason: string | null;
  progress: CategoryProgress;
}

export function initialProgress(category: CategoryId, now = Date.now()): CategoryProgress {
  return { category, level: MIN_LEVEL, maxLevel: MIN_LEVEL, speedFactor: 1, recent: [], updatedAt: now };
}

export function mean(xs: readonly number[]): number {
  return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0;
}

export function stdDev(xs: readonly number[]): number {
  if (xs.length < 2) return 0;
  const m = mean(xs);
  return Math.sqrt(mean(xs.map((x) => (x - m) ** 2)));
}

const pct = (x: number) => `${Math.round(x * 100)} %`;

function isSlow(r: RecentResult, rules: AdaptiveRules): boolean {
  if (r.timedOut) return true;
  if (r.responseLimitMs) return r.responseTimeMs > r.responseLimitMs * rules.slowResponseRatio;
  return r.responseTimeMs / 1000 / Math.max(1, r.itemCount) > rules.slowSecondsPerItem;
}

/**
 * Registra una ronda y decide el siguiente nivel / velocidad.
 * `autoSpeed`: si está activo, también se ajusta el factor de velocidad.
 */
export function applyResult(current: CategoryProgress, result: RecentResult, options: { autoSpeed: boolean; rules?: AdaptiveRules }): AdaptiveDecision {
  const rules = options.rules ?? DEFAULT_RULES;
  const recent = [...current.recent, result].slice(-rules.historySize);
  const level = clampLevel(current.level);
  // Solo cuentan para el ascenso las rondas jugadas en el nivel actual.
  const sameLevel: RecentResult[] = [];
  for (let i = recent.length - 1; i >= 0 && recent[i].level === level; i--) sameLevel.unshift(recent[i]);

  const reasons: string[] = [];
  let action: AdaptiveAction = 'hold';

  const lastN = sameLevel.slice(-rules.demoteWindow);
  if (result.level === level && result.accuracy < rules.demoteSingleAccuracy && level > MIN_LEVEL) {
    action = 'demote';
    reasons.push(`Precisión de ${pct(result.accuracy)} en esta ronda, por debajo del ${pct(rules.demoteSingleAccuracy)}.`);
  } else if (lastN.length >= rules.demoteWindow && mean(lastN.map((r) => r.accuracy)) < rules.demoteMeanAccuracy && level > MIN_LEVEL) {
    action = 'demote';
    reasons.push(`Media de ${pct(mean(lastN.map((r) => r.accuracy)))} en las últimas ${rules.demoteWindow} rondas (umbral ${pct(rules.demoteMeanAccuracy)}).`);
  } else if (sameLevel.length >= rules.windowSize) {
    const window = sameLevel.slice(-rules.windowSize);
    const accs = window.map((r) => r.accuracy);
    const m = mean(accs);
    const min = Math.min(...accs);
    const sd = stdDev(accs);
    const slow = window.filter((r) => isSlow(r, rules)).length;
    const accurate = m >= rules.promoteMeanAccuracy && min >= rules.promoteMinAccuracy;
    const consistent = sd <= rules.maxStdDev;
    if (accurate && consistent && slow === 0) {
      if (level < MAX_LEVEL) {
        action = 'promote';
        reasons.push(`Precisión media de ${pct(m)} y mínima de ${pct(min)} en ${rules.windowSize} rondas seguidas.`);
        reasons.push('Rendimiento consistente y respuestas con margen de tiempo.');
      } else {
        reasons.push('Has alcanzado el nivel máximo de esta categoría.');
      }
    } else if (accurate && consistent) {
      reasons.push(`Precisión alta (${pct(m)}), pero ${slow} de ${rules.windowSize} respuestas fueron lentas: se mantiene el nivel para consolidar.`);
    } else if (accurate) {
      reasons.push(`Precisión media alta (${pct(m)}) pero irregular (variación ${pct(sd)}): se mantiene el nivel.`);
    } else {
      reasons.push(`Precisión media de ${pct(m)}: hace falta un ${pct(rules.promoteMeanAccuracy)} sostenido para subir.`);
    }
  } else {
    const remaining = rules.windowSize - sameLevel.length;
    reasons.push(`${remaining === 1 ? 'Falta 1 ronda' : `Faltan ${remaining} rondas`} en este nivel para valorar un ascenso.`);
  }

  const nextLevel = clampLevel(action === 'promote' ? level + 1 : action === 'demote' ? level - 1 : level);

  // Velocidad automática de exposición (independiente del nivel).
  let speedFactor = current.speedFactor;
  let speedReason: string | null = null;
  if (options.autoSpeed && action === 'hold') {
    if (result.accuracy >= rules.speedUpAccuracy) {
      speedFactor = Math.max(rules.minSpeedFactor, speedFactor * rules.speedStepDown);
      speedReason = `Precisión de ${pct(result.accuracy)}: la exposición será un ${Math.round((1 - rules.speedStepDown) * 100)} % más corta.`;
    } else if (result.accuracy < rules.slowDownAccuracy) {
      speedFactor = Math.min(rules.maxSpeedFactor, speedFactor * rules.speedStepUp);
      speedReason = `Precisión de ${pct(result.accuracy)}: la exposición será un ${Math.round((rules.speedStepUp - 1) * 100)} % más larga.`;
    }
  } else if (action !== 'hold') {
    // Al cambiar de nivel la curva ya ajusta los tiempos: se reinicia la velocidad.
    speedFactor = 1;
    if (options.autoSpeed && current.speedFactor !== 1) speedReason = 'Nuevo nivel: la velocidad vuelve al valor de referencia.';
  }
  speedFactor = Math.round(speedFactor * 1000) / 1000;

  const progress: CategoryProgress = {
    category: current.category,
    level: nextLevel,
    maxLevel: Math.max(current.maxLevel, nextLevel),
    speedFactor,
    recent,
    updatedAt: result.at,
  };

  return {
    action,
    previousLevel: level,
    nextLevel,
    previousSpeedFactor: current.speedFactor,
    nextSpeedFactor: speedFactor,
    reasons,
    speedReason,
    progress,
  };
}

/** Texto de recomendación para la pantalla de resultados. */
export function recommendationText(decision: Pick<AdaptiveDecision, 'action' | 'nextLevel'>): string {
  switch (decision.action) {
    case 'promote':
      return `Sube al nivel ${decision.nextLevel}.`;
    case 'demote':
      return `Baja al nivel ${decision.nextLevel} para consolidar.`;
    default:
      return `Continúa en el nivel ${decision.nextLevel}.`;
  }
}
