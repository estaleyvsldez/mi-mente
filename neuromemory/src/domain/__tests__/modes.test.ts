import { EXERCISE_TYPES } from '../catalog';
import { MODE_IDS, type ModeId } from '../core/types';
import { generateExercise } from '../generation';
import {
  ASSESSMENT_BATTERY,
  assessmentIndex,
  dailyPlan,
  enduranceTrend,
  livesLeft,
  MODE_DEFAULTS,
  planNextRound,
  plannedRoundCount,
  type PlannerState,
  type RoundOutcome,
  type SessionConfig,
} from '../modes/planner';

const config = (mode: ModeId, extra: Partial<SessionConfig> = {}): SessionConfig => ({
  mode,
  category: null,
  typeId: null,
  rounds: null,
  difficulty: { kind: 'adaptive' },
  autoSpeed: false,
  exposureOverrideMs: null,
  options: {},
  seed: 1234,
  dateKey: '2026-12-13',
  ...extra,
});

const state = (outcomes: RoundOutcome[] = [], elapsedMs = 0): PlannerState => ({
  roundIndex: outcomes.length,
  outcomes,
  progress: {},
  elapsedMs,
});

/** Simula una sesión completa con una precisión constante. */
function runSession(cfg: SessionConfig, accuracy: number, maxRounds = 60) {
  const outcomes: RoundOutcome[] = [];
  const planned = [];
  for (let i = 0; i < maxRounds; i++) {
    const next = planNextRound(cfg, state(outcomes, i * 20000));
    if (!next) break;
    planned.push(next);
    outcomes.push({ category: next.category, typeId: next.spec.typeId, level: next.spec.params.level, accuracy });
  }
  return planned;
}

describe('planificador de modos', () => {
  it.each(MODE_IDS)('%s: todas las rondas planificadas generan ejercicios válidos', (mode) => {
    const planned = runSession(config(mode), 0.85);
    expect(planned.length).toBeGreaterThan(0);
    for (const r of planned) {
      const ex = generateExercise(r.spec);
      expect(ex.steps.length).toBeGreaterThan(0);
      expect(EXERCISE_TYPES[r.spec.typeId].category).toBe(r.category);
    }
  });

  it('libre: respeta categoría, ejercicio y número de rondas', () => {
    const planned = runSession(config('free', { category: 'colors', typeId: 'col-pattern', rounds: 3 }), 1);
    expect(planned).toHaveLength(3);
    expect(planned.every((p) => p.spec.typeId === 'col-pattern')).toBe(true);
    expect(planned.every((p) => p.adaptive)).toBe(true);
  });

  it('libre con dificultad personalizada no altera el progreso adaptativo', () => {
    const cfg = config('free', {
      category: 'numbers',
      typeId: 'num-sequence',
      difficulty: {
        kind: 'custom',
        params: {
          level: 1,
          itemCount: 12,
          exposureMs: 200,
          isiMs: 100,
          responseTimeLimitMs: null,
          retentionDelayMs: 0,
          distractorSimilarity: 0,
          simultaneous: 1,
          complexity: 0,
        },
      },
    });
    const r = planNextRound(cfg, state())!;
    expect(r.adaptive).toBe(false);
    expect(r.spec.params.itemCount).toBe(12);
    expect(r.spec.params.exposureMs).toBe(200);
    expect(r.spec.params.responseTimeLimitMs).toBeNull();
  });

  it('la exposición elegida por el usuario se aplica', () => {
    const r = planNextRound(config('free', { category: 'numbers', exposureOverrideMs: 500 }), state())!;
    expect(r.spec.params.exposureMs).toBe(500);
    expect(r.adaptive).toBe(false);
  });

  it('diario: plan determinista de 5 categorías distintas', () => {
    const a = dailyPlan('2026-12-13');
    expect(a).toEqual(dailyPlan('2026-12-13'));
    expect(a).toHaveLength(5);
    expect(new Set(a.map((x) => x.category)).size).toBe(5);
    expect(dailyPlan('2026-12-14')).not.toEqual(a);
  });

  it('progresivo: sube de nivel al superar y termina sin vidas', () => {
    const cfg = config('progressive', { category: 'numbers', difficulty: { kind: 'level', level: 3 } });
    const passing = runSession(cfg, 0.9, 5);
    expect(passing.map((p) => p.spec.params.level)).toEqual([3, 4, 5, 6, 7]);
    const failing = runSession(cfg, 0.5);
    expect(failing).toHaveLength(MODE_DEFAULTS.progressiveLives);
    expect(failing.every((p) => p.spec.params.level === 3)).toBe(true);
    expect(livesLeft(state([{ category: 'numbers', typeId: 'num-sequence', level: 3, accuracy: 0.2 }]))).toBe(2);
  });

  it('contrarreloj: termina al agotar el tiempo y reduce el tiempo de respuesta', () => {
    const cfg = config('timeAttack');
    expect(planNextRound(cfg, state([], MODE_DEFAULTS.timeAttackBudgetMs))).toBeNull();
    const r = planNextRound(cfg, state())!;
    expect(r.spec.params.responseTimeLimitMs).not.toBeNull();
    expect(plannedRoundCount(cfg)).toBeNull();
  });

  it('resistencia: 20 rondas', () => {
    expect(runSession(config('endurance'), 0.8)).toHaveLength(MODE_DEFAULTS.enduranceRounds);
  });

  it('inversa: siempre recuerdo inverso en ejercicios que lo admiten', () => {
    for (const r of runSession(config('reverse'), 0.8)) {
      const info = EXERCISE_TYPES[r.spec.typeId];
      expect(info.supportsReverse || r.spec.typeId === 'num-reverse').toBe(true);
      expect(r.spec.options.recallOrder).toBe('reverse');
    }
  });

  it('multitarea: siempre con tarea secundaria', () => {
    for (const r of runSession(config('multitask'), 0.8)) {
      expect(r.spec.options.multitask).toBe(true);
      expect(generateExercise(r.spec).steps.some((s) => s.secondary)).toBe(true);
    }
  });

  it('mixto: alterna con memoria mixta', () => {
    const cats = runSession(config('mixed'), 0.8).map((r) => r.category);
    expect(cats.filter((_, i) => i % 2 === 1).every((c) => c === 'mixed')).toBe(true);
  });

  it('evaluación: batería fija, parámetros constantes y sin efecto adaptativo', () => {
    const a = runSession(config('assessment', { seed: 1 }), 0.8);
    const b = runSession(config('assessment', { seed: 2 }), 0.3);
    expect(a.map((r) => r.spec.typeId)).toEqual(ASSESSMENT_BATTERY.map((t) => t.typeId));
    expect(a.map((r) => r.spec.params)).toEqual(b.map((r) => r.spec.params));
    expect(a.every((r) => !r.adaptive)).toBe(true);
    expect(assessmentIndex([1, 0.5])).toBe(75);
  });

  it('tendencia de resistencia', () => {
    expect(enduranceTrend([1, 1, 0.5, 0.5])).toEqual({ firstHalf: 1, secondHalf: 0.5, delta: -0.5 });
    expect(enduranceTrend([1])).toBeNull();
  });
});
