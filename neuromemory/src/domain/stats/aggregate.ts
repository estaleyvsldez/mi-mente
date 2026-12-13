import type { CategoryId } from '../core/types';
import { CATEGORY_IDS } from '../core/types';
import type { CategoryProgress } from '../difficulty/adaptive';
import { addDays, addMonths, dayKey, startOfDay, startOfMonth, startOfWeek } from './dates';
import type { RoundRecord, SessionRecord } from './records';

export interface StreakInfo {
  current: number;
  longest: number;
  trainedToday: boolean;
}

/** Racha de días consecutivos con al menos una ronda (actual: termina hoy o ayer). */
export function computeStreak(timestamps: readonly number[], now = Date.now()): StreakInfo {
  const days = new Set(timestamps.map((t) => dayKey(t)));
  if (days.size === 0) return { current: 0, longest: 0, trainedToday: false };
  const sorted = [...days].sort();
  let longest = 1;
  let run = 1;
  for (let i = 1; i < sorted.length; i++) {
    const prev = new Date(`${sorted[i - 1]}T12:00:00`);
    const cur = new Date(`${sorted[i]}T12:00:00`);
    const diff = Math.round((cur.getTime() - prev.getTime()) / 86400000);
    run = diff === 1 ? run + 1 : 1;
    longest = Math.max(longest, run);
  }
  const today = startOfDay(now);
  const trainedToday = days.has(dayKey(today));
  let cursor = trainedToday ? today : addDays(today, -1);
  let current = 0;
  while (days.has(dayKey(cursor))) {
    current++;
    cursor = addDays(cursor, -1);
  }
  return { current, longest, trainedToday };
}

export interface Bucket {
  start: number;
  rounds: number;
  accuracy: number | null;
  score: number;
  durationMs: number;
  /** Tiempo medio de respuesta por elemento (ms). */
  msPerItem: number | null;
}

function bucketize(rounds: readonly RoundRecord[], starts: number[], ends: number[]): Bucket[] {
  return starts.map((start, i) => {
    const inside = rounds.filter((r) => r.createdAt >= start && r.createdAt < ends[i]);
    const acc = inside.length ? inside.reduce((a, r) => a + r.accuracy, 0) / inside.length : null;
    const items = inside.reduce((a, r) => a + r.itemCount, 0);
    return {
      start,
      rounds: inside.length,
      accuracy: acc,
      score: inside.reduce((a, r) => a + r.score, 0),
      durationMs: inside.reduce((a, r) => a + r.durationMs, 0),
      msPerItem: items ? inside.reduce((a, r) => a + r.responseTimeMs, 0) / items : null,
    };
  });
}

export function dailySeries(rounds: readonly RoundRecord[], days: number, now = Date.now()): Bucket[] {
  const today = startOfDay(now);
  const starts = Array.from({ length: days }, (_, i) => addDays(today, i - days + 1));
  return bucketize(
    rounds,
    starts,
    starts.map((s) => addDays(s, 1)),
  );
}

export function weeklySeries(rounds: readonly RoundRecord[], weeks: number, now = Date.now()): Bucket[] {
  const thisWeek = startOfWeek(now);
  const starts = Array.from({ length: weeks }, (_, i) => addDays(thisWeek, (i - weeks + 1) * 7));
  return bucketize(
    rounds,
    starts,
    starts.map((s) => addDays(s, 7)),
  );
}

export function monthlySeries(rounds: readonly RoundRecord[], months: number, now = Date.now()): Bucket[] {
  const thisMonth = startOfMonth(now);
  const starts = Array.from({ length: months }, (_, i) => addMonths(thisMonth, i - months + 1));
  return bucketize(
    rounds,
    starts,
    starts.map((s) => addMonths(s, 1)),
  );
}

export interface CategoryStats {
  category: CategoryId;
  rounds: number;
  accuracy: number | null;
  bestScore: number;
  maxLevel: number;
  currentLevel: number;
  avgResponseMsPerItem: number | null;
  /** Precisión de las últimas 5 rondas menos la de las 5 anteriores. */
  trend: number | null;
}

export interface OverviewStats {
  totalRounds: number;
  totalSessions: number;
  accuracy: number | null;
  bestRoundScore: number;
  bestSessionScore: number;
  totalDurationMs: number;
  streak: StreakInfo;
  maxLevel: number;
  avgResponseMsPerItem: number | null;
  categories: CategoryStats[];
}

function avg(xs: number[]): number | null {
  return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null;
}

export function categoryStats(rounds: readonly RoundRecord[], progress: Partial<Record<CategoryId, CategoryProgress>>): CategoryStats[] {
  return CATEGORY_IDS.map((category) => {
    const rs = rounds.filter((r) => r.category === category).sort((a, b) => a.createdAt - b.createdAt);
    const items = rs.reduce((a, r) => a + r.itemCount, 0);
    const last5 = rs.slice(-5).map((r) => r.accuracy);
    const prev5 = rs.slice(-10, -5).map((r) => r.accuracy);
    const p = progress[category];
    return {
      category,
      rounds: rs.length,
      accuracy: avg(rs.map((r) => r.accuracy)),
      bestScore: rs.reduce((m, r) => Math.max(m, r.score), 0),
      maxLevel: Math.max(p?.maxLevel ?? 0, ...rs.map((r) => r.level), rs.length || p ? 1 : 0),
      currentLevel: p?.level ?? 1,
      avgResponseMsPerItem: items ? rs.reduce((a, r) => a + r.responseTimeMs, 0) / items : null,
      trend: last5.length >= 3 && prev5.length >= 3 ? avg(last5)! - avg(prev5)! : null,
    };
  });
}

export function overview(
  rounds: readonly RoundRecord[],
  sessions: readonly SessionRecord[],
  progress: Partial<Record<CategoryId, CategoryProgress>>,
  now = Date.now(),
): OverviewStats {
  const cats = categoryStats(rounds, progress);
  const items = rounds.reduce((a, r) => a + r.itemCount, 0);
  const finished = sessions.filter((s) => s.status === 'completed');
  return {
    totalRounds: rounds.length,
    totalSessions: finished.length,
    accuracy: avg(rounds.map((r) => r.accuracy)),
    bestRoundScore: rounds.reduce((m, r) => Math.max(m, r.score), 0),
    bestSessionScore: finished.reduce((m, s) => Math.max(m, s.score), 0),
    totalDurationMs: rounds.reduce((a, r) => a + r.durationMs, 0),
    streak: computeStreak(
      rounds.map((r) => r.createdAt),
      now,
    ),
    maxLevel: Math.max(0, ...cats.map((c) => c.maxLevel)),
    avgResponseMsPerItem: items ? rounds.reduce((a, r) => a + r.responseTimeMs, 0) / items : null,
    categories: cats,
  };
}

/** Comparación de una ronda con las anteriores del mismo ejercicio. */
export interface RoundComparison {
  previousCount: number;
  previousAvgAccuracy: number | null;
  previousBestScore: number;
  isPersonalBest: boolean;
  deltaAccuracy: number | null;
}

export function compareWithHistory(current: RoundRecord, history: readonly RoundRecord[]): RoundComparison {
  const prev = history.filter((r) => r.typeId === current.typeId && r.id !== current.id && r.createdAt <= current.createdAt);
  const prevAvg = avg(prev.map((r) => r.accuracy));
  const prevBest = prev.reduce((m, r) => Math.max(m, r.score), 0);
  return {
    previousCount: prev.length,
    previousAvgAccuracy: prevAvg,
    previousBestScore: prevBest,
    isPersonalBest: current.score > prevBest && current.score > 0,
    deltaAccuracy: prevAvg === null ? null : current.accuracy - prevAvg,
  };
}
