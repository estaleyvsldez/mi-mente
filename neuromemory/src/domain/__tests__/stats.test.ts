import { ACHIEVEMENTS, newlyUnlocked, type AchievementContext } from '../motivation/achievements';
import { dailyGoalProgress, weeklyChallenges } from '../motivation/goals';
import { compareWithHistory, computeStreak, monthlySeries, overview, weeklySeries } from '../stats/aggregate';
import { addDays, dayKey, isoWeekKey } from '../stats/dates';
import type { RoundRecord, SessionRecord } from '../stats/records';

const NOW = new Date(2026, 11, 13, 18, 0, 0).getTime(); // domingo 13-dic-2026

let counter = 0;
function round(partial: Partial<RoundRecord> = {}): RoundRecord {
  counter++;
  return {
    id: `r${counter}`,
    sessionId: 's1',
    index: 0,
    createdAt: NOW,
    mode: 'free',
    category: 'numbers',
    typeId: 'num-sequence',
    level: 1,
    itemCount: 5,
    exposureMs: 1000,
    responseTimeMs: 5000,
    responseLimitMs: 30000,
    timedOut: false,
    accuracy: 0.8,
    correct: 4,
    errors: 1,
    misplaced: 0,
    omitted: 1,
    intrusions: 0,
    total: 5,
    score: 50,
    secondaryAccuracy: null,
    durationMs: 20000,
    adaptive: true,
    ...partial,
  };
}

describe('rachas', () => {
  it('cuenta días consecutivos hasta hoy', () => {
    const ts = [0, -1, -2, -4].map((d) => addDays(NOW, d));
    expect(computeStreak(ts, NOW)).toEqual({ current: 3, longest: 3, trainedToday: true });
  });
  it('la racha sigue viva si se entrenó ayer', () => {
    expect(computeStreak([addDays(NOW, -1), addDays(NOW, -2)], NOW).current).toBe(2);
  });
  it('se rompe si el último entrenamiento fue anteayer', () => {
    expect(computeStreak([addDays(NOW, -2)], NOW).current).toBe(0);
  });
  it('varias rondas el mismo día cuentan una vez', () => {
    expect(computeStreak([NOW, NOW - 1000, NOW - 2000], NOW).current).toBe(1);
  });
  it('sin datos', () => {
    expect(computeStreak([], NOW)).toEqual({ current: 0, longest: 0, trainedToday: false });
  });
});

describe('series y resumen', () => {
  const rounds = [
    round({ createdAt: NOW, accuracy: 1, score: 100 }),
    round({ createdAt: addDays(NOW, -8), accuracy: 0.5, category: 'colors', typeId: 'col-sequence', level: 4 }),
    round({ createdAt: addDays(NOW, -40), accuracy: 0.6 }),
  ];
  it('evolución semanal', () => {
    const w = weeklySeries(rounds, 4, NOW);
    expect(w).toHaveLength(4);
    expect(w[3].rounds).toBe(1);
    expect(w[3].accuracy).toBe(1);
    expect(w[2].rounds).toBe(1);
    expect(w[0].accuracy).toBeNull();
  });
  it('evolución mensual', () => {
    const m = monthlySeries(rounds, 3, NOW);
    expect(m.map((b) => b.rounds)).toEqual([0, 1, 2]);
  });
  it('resumen general y por categoría', () => {
    const sessions: SessionRecord[] = [
      {
        id: 's1',
        mode: 'free',
        category: 'numbers',
        startedAt: NOW,
        endedAt: NOW,
        status: 'completed',
        roundsCompleted: 3,
        accuracy: 0.7,
        score: 150,
        durationMs: 60000,
        maxLevel: 4,
      },
      {
        id: 's2',
        mode: 'free',
        category: 'numbers',
        startedAt: NOW,
        endedAt: null,
        status: 'abandoned',
        roundsCompleted: 0,
        accuracy: 0,
        score: 999,
        durationMs: 0,
        maxLevel: 1,
      },
    ];
    const o = overview(rounds, sessions, {}, NOW);
    expect(o.totalRounds).toBe(3);
    expect(o.totalSessions).toBe(1);
    expect(o.bestSessionScore).toBe(150);
    expect(o.accuracy).toBeCloseTo(0.7);
    expect(o.totalDurationMs).toBe(60000);
    expect(o.maxLevel).toBe(4);
    expect(o.avgResponseMsPerItem).toBe(1000);
    const colors = o.categories.find((c) => c.category === 'colors')!;
    expect(colors.rounds).toBe(1);
    expect(colors.maxLevel).toBe(4);
    expect(o.categories.find((c) => c.category === 'spatial')!.rounds).toBe(0);
  });
  it('comparación con intentos anteriores y récord personal', () => {
    const old = round({ createdAt: NOW - 5000, score: 80, accuracy: 0.6 });
    const cur = round({ createdAt: NOW, score: 120, accuracy: 0.9 });
    const c = compareWithHistory(cur, [old, cur]);
    expect(c.previousCount).toBe(1);
    expect(c.isPersonalBest).toBe(true);
    expect(c.deltaAccuracy).toBeCloseTo(0.3);
  });
});

describe('motivación', () => {
  const ctx = (rounds: RoundRecord[], extra: Partial<AchievementContext> = {}): AchievementContext => ({
    rounds,
    sessions: [],
    progress: {},
    dailyCompleted: 0,
    now: NOW,
    ...extra,
  });

  it('desbloquea logros solo cuando se cumplen y no repite los ya obtenidos', () => {
    expect(newlyUnlocked(ctx([]), new Set())).toHaveLength(0);
    const first = newlyUnlocked(ctx([round({ accuracy: 1 })]), new Set()).map((a) => a.id);
    expect(first).toEqual(expect.arrayContaining(['first-round', 'perfect-1']));
    expect(newlyUnlocked(ctx([round({ accuracy: 1 })]), new Set(first))).toHaveLength(0);
  });

  it('todos los logros tienen objetivos positivos e identificadores únicos', () => {
    expect(new Set(ACHIEVEMENTS.map((a) => a.id)).size).toBe(ACHIEVEMENTS.length);
    for (const a of ACHIEVEMENTS) expect(a.measure(ctx([])).target).toBeGreaterThan(0);
  });

  it('objetivo diario', () => {
    const today = [round(), round(), round({ createdAt: addDays(NOW, -1) })];
    const g = dailyGoalProgress(today, { rounds: 2, minutes: 0 }, NOW);
    expect(g.doneRounds).toBe(2);
    expect(g.completed).toBe(true);
    expect(dailyGoalProgress(today, { rounds: 2, minutes: 5 }, NOW).completed).toBe(false);
  });

  it('desafíos semanales deterministas y con progreso de la semana actual', () => {
    const a = weeklyChallenges([round(), round({ createdAt: addDays(NOW, -14) })], NOW);
    const b = weeklyChallenges([], NOW);
    expect(a.challenges.map((c) => c.id)).toEqual(b.challenges.map((c) => c.id));
    expect(a.challenges).toHaveLength(3);
    expect(a.weekKey).toBe('2026-W50');
    for (const c of a.challenges) expect(c.current).toBeLessThanOrEqual(c.target);
  });

  it('claves de fecha', () => {
    expect(dayKey(NOW)).toBe('2026-12-13');
    expect(isoWeekKey(new Date(2027, 0, 1).getTime())).toBe('2026-W53');
    expect(isoWeekKey(new Date(2026, 0, 1).getTime())).toBe('2026-W01');
  });
});
