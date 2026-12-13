import { CATEGORY_IDS } from '../core/types';
import type { CategoryId } from '../core/types';
import type { CategoryProgress } from '../difficulty/adaptive';
import { computeStreak } from '../stats/aggregate';
import type { RoundRecord, SessionRecord } from '../stats/records';

export interface AchievementContext {
  rounds: readonly RoundRecord[];
  sessions: readonly SessionRecord[];
  progress: Partial<Record<CategoryId, CategoryProgress>>;
  dailyCompleted: number;
  now: number;
}

export type AchievementTier = 'bronze' | 'silver' | 'gold';

export interface AchievementDef {
  id: string;
  title: string;
  description: string;
  tier: AchievementTier;
  /** Progreso hacia el logro: valor actual y objetivo. */
  measure(ctx: AchievementContext): { current: number; target: number };
}

const completed = (ctx: AchievementContext) => ctx.sessions.filter((s) => s.status === 'completed');
const maxLevel = (ctx: AchievementContext) =>
  Math.max(1, ...ctx.rounds.filter((r) => r.mode !== 'assessment').map((r) => r.level), ...Object.values(ctx.progress).map((p) => p?.maxLevel ?? 1));
const perfect = (ctx: AchievementContext) => ctx.rounds.filter((r) => r.accuracy >= 0.999 && r.itemCount >= 4).length;
const streakLongest = (ctx: AchievementContext) =>
  computeStreak(
    ctx.rounds.map((r) => r.createdAt),
    ctx.now,
  ).longest;

export const ACHIEVEMENTS: readonly AchievementDef[] = [
  {
    id: 'first-round',
    title: 'Primer paso',
    description: 'Completa tu primera ronda.',
    tier: 'bronze',
    measure: (c) => ({ current: Math.min(1, c.rounds.length), target: 1 }),
  },
  { id: 'sessions-10', title: 'Hábito', description: 'Completa 10 sesiones.', tier: 'bronze', measure: (c) => ({ current: completed(c).length, target: 10 }) },
  {
    id: 'sessions-50',
    title: 'Constancia',
    description: 'Completa 50 sesiones.',
    tier: 'silver',
    measure: (c) => ({ current: completed(c).length, target: 50 }),
  },
  {
    id: 'sessions-200',
    title: 'Dedicación',
    description: 'Completa 200 sesiones.',
    tier: 'gold',
    measure: (c) => ({ current: completed(c).length, target: 200 }),
  },
  {
    id: 'perfect-1',
    title: 'Sin fallos',
    description: 'Una ronda perfecta de al menos 4 elementos.',
    tier: 'bronze',
    measure: (c) => ({ current: Math.min(1, perfect(c)), target: 1 }),
  },
  {
    id: 'perfect-25',
    title: 'Precisión quirúrgica',
    description: '25 rondas perfectas.',
    tier: 'silver',
    measure: (c) => ({ current: perfect(c), target: 25 }),
  },
  {
    id: 'streak-3',
    title: 'Tres en raya',
    description: 'Entrena 3 días seguidos.',
    tier: 'bronze',
    measure: (c) => ({ current: streakLongest(c), target: 3 }),
  },
  {
    id: 'streak-7',
    title: 'Semana completa',
    description: 'Entrena 7 días seguidos.',
    tier: 'silver',
    measure: (c) => ({ current: streakLongest(c), target: 7 }),
  },
  {
    id: 'streak-30',
    title: 'Mes imparable',
    description: 'Entrena 30 días seguidos.',
    tier: 'gold',
    measure: (c) => ({ current: streakLongest(c), target: 30 }),
  },
  {
    id: 'level-5',
    title: 'En marcha',
    description: 'Alcanza el nivel 5 en alguna categoría.',
    tier: 'bronze',
    measure: (c) => ({ current: maxLevel(c), target: 5 }),
  },
  {
    id: 'level-12',
    title: 'Avanzado',
    description: 'Alcanza el nivel 12 en alguna categoría.',
    tier: 'silver',
    measure: (c) => ({ current: maxLevel(c), target: 12 }),
  },
  {
    id: 'level-20',
    title: 'Experto',
    description: 'Alcanza el nivel 20 en alguna categoría.',
    tier: 'gold',
    measure: (c) => ({ current: maxLevel(c), target: 20 }),
  },
  {
    id: 'all-categories',
    title: 'Explorador',
    description: 'Entrena en las ocho categorías.',
    tier: 'silver',
    measure: (c) => ({ current: new Set(c.rounds.map((r) => r.category)).size, target: CATEGORY_IDS.length }),
  },
  {
    id: 'fast-eye',
    title: 'Ojo rápido',
    description: 'Ronda con un 90 % o más y exposición de 300 ms o menos.',
    tier: 'silver',
    measure: (c) => ({ current: c.rounds.some((r) => r.accuracy >= 0.9 && r.exposureMs <= 300 && r.itemCount >= 4) ? 1 : 0, target: 1 }),
  },
  {
    id: 'digits-9',
    title: 'Nueve dígitos',
    description: 'Recuerda sin errores una secuencia de 9 o más dígitos.',
    tier: 'silver',
    measure: (c) => ({ current: c.rounds.some((r) => r.category === 'numbers' && r.itemCount >= 9 && r.accuracy >= 0.999) ? 1 : 0, target: 1 }),
  },
  {
    id: 'endurance',
    title: 'Fondo',
    description: 'Termina una sesión de resistencia.',
    tier: 'silver',
    measure: (c) => ({ current: completed(c).some((s) => s.mode === 'endurance') ? 1 : 0, target: 1 }),
  },
  {
    id: 'assessment',
    title: 'Punto de referencia',
    description: 'Completa una evaluación estandarizada.',
    tier: 'bronze',
    measure: (c) => ({ current: completed(c).some((s) => s.mode === 'assessment') ? 1 : 0, target: 1 }),
  },
  {
    id: 'multitask',
    title: 'Doble atención',
    description: 'Ronda multitarea con un 80 % en ambas tareas.',
    tier: 'silver',
    measure: (c) => ({ current: c.rounds.some((r) => r.secondaryAccuracy !== null && r.secondaryAccuracy >= 0.8 && r.accuracy >= 0.8) ? 1 : 0, target: 1 }),
  },
  {
    id: 'hour',
    title: 'Primera hora',
    description: 'Acumula 60 minutos de entrenamiento.',
    tier: 'bronze',
    measure: (c) => ({ current: Math.floor(c.rounds.reduce((a, r) => a + r.durationMs, 0) / 60000), target: 60 }),
  },
  {
    id: 'daily-7',
    title: 'Siete desafíos',
    description: 'Completa 7 desafíos diarios.',
    tier: 'silver',
    measure: (c) => ({ current: c.dailyCompleted, target: 7 }),
  },
];

export function isUnlocked(def: AchievementDef, ctx: AchievementContext): boolean {
  const { current, target } = def.measure(ctx);
  return current >= target;
}

/** Logros recién desbloqueados respecto a los ya guardados. */
export function newlyUnlocked(ctx: AchievementContext, alreadyUnlocked: ReadonlySet<string>): AchievementDef[] {
  return ACHIEVEMENTS.filter((a) => !alreadyUnlocked.has(a.id) && isUnlocked(a, ctx));
}
