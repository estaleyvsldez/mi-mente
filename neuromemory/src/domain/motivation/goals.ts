import { CATEGORIES } from '../catalog';
import { CATEGORY_IDS } from '../core/types';
import type { CategoryId } from '../core/types';
import { createRng } from '../core/rng';
import { addDays, dayKey, isoWeekKey, startOfWeek } from '../stats/dates';
import type { RoundRecord } from '../stats/records';

export interface DailyGoalProgress {
  targetRounds: number;
  doneRounds: number;
  targetMinutes: number;
  doneMinutes: number;
  completed: boolean;
}

export function dailyGoalProgress(
  rounds: readonly RoundRecord[],
  goal: { rounds: number; minutes: number },
  now = Date.now(),
): DailyGoalProgress {
  const today = dayKey(now);
  const todays = rounds.filter((r) => dayKey(r.createdAt) === today);
  const minutes = todays.reduce((a, r) => a + r.durationMs, 0) / 60000;
  return {
    targetRounds: goal.rounds,
    doneRounds: todays.length,
    targetMinutes: goal.minutes,
    doneMinutes: Math.floor(minutes),
    completed: todays.length >= goal.rounds && minutes >= goal.minutes,
  };
}

export interface WeeklyChallenge {
  id: string;
  title: string;
  description: string;
  current: number;
  target: number;
  completed: boolean;
}

type ChallengeTemplate = (ctx: { category: CategoryId; rounds: readonly RoundRecord[] }) => Omit<WeeklyChallenge, 'completed'>;

const TEMPLATES: ChallengeTemplate[] = [
  ({ category, rounds }) => ({
    id: `cat-rounds-${category}`,
    title: `Semana de ${CATEGORIES[category].title.toLowerCase()}`,
    description: `Completa 10 rondas de ${CATEGORIES[category].title.toLowerCase()}.`,
    current: rounds.filter((r) => r.category === category).length,
    target: 10,
  }),
  ({ rounds }) => ({
    id: 'accurate-8',
    title: 'Alta precisión',
    description: 'Consigue un 85 % o más en 8 rondas.',
    current: rounds.filter((r) => r.accuracy >= 0.85).length,
    target: 8,
  }),
  ({ rounds }) => ({
    id: 'days-4',
    title: 'Cuatro días',
    description: 'Entrena al menos 4 días distintos esta semana.',
    current: new Set(rounds.map((r) => dayKey(r.createdAt))).size,
    target: 4,
  }),
  ({ rounds }) => ({
    id: 'variety-5',
    title: 'Variedad',
    description: 'Entrena 5 categorías diferentes.',
    current: new Set(rounds.map((r) => r.category)).size,
    target: 5,
  }),
  ({ rounds }) => ({
    id: 'score-1500',
    title: 'Mil quinientos',
    description: 'Suma 1.500 puntos esta semana.',
    current: rounds.reduce((a, r) => a + r.score, 0),
    target: 1500,
  }),
  ({ rounds }) => ({
    id: 'reverse-6',
    title: 'Del revés',
    description: 'Completa 6 rondas en modo memoria inversa.',
    current: rounds.filter((r) => r.mode === 'reverse').length,
    target: 6,
  }),
  ({ rounds }) => ({
    id: 'minutes-45',
    title: 'Tres cuartos de hora',
    description: 'Acumula 45 minutos de entrenamiento.',
    current: Math.floor(rounds.reduce((a, r) => a + r.durationMs, 0) / 60000),
    target: 45,
  }),
];

/** Tres desafíos semanales deterministas para la semana de `now`. */
export function weeklyChallenges(allRounds: readonly RoundRecord[], now = Date.now()): { weekKey: string; challenges: WeeklyChallenge[] } {
  const weekKey = isoWeekKey(now);
  const start = startOfWeek(now);
  const end = addDays(start, 7);
  const rounds = allRounds.filter((r) => r.createdAt >= start && r.createdAt < end);
  const rng = createRng(`weekly:${weekKey}`);
  const category = rng.pick(CATEGORY_IDS);
  const chosen = rng.sample(TEMPLATES, 3);
  return {
    weekKey,
    challenges: chosen.map((tpl) => {
      const c = tpl({ category, rounds });
      return { ...c, current: Math.min(c.current, c.target), completed: c.current >= c.target };
    }),
  };
}
