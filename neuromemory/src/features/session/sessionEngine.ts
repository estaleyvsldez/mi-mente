import type { CategoryId, Evaluation, Exercise, RecallResponse, SecondaryResult } from '../../domain/core/types';
import { applyResult, initialProgress, type AdaptiveDecision, type CategoryProgress } from '../../domain/difficulty/adaptive';
import { evaluateRecall, evaluateSecondary, scoreRound } from '../../domain/evaluation/evaluate';
import { generateExercise } from '../../domain/generation';
import { newlyUnlocked, type AchievementDef } from '../../domain/motivation/achievements';
import {
  assessmentIndex,
  enduranceTrend,
  planNextRound,
  type PlannedRound,
  type RoundOutcome,
  type SessionConfig,
} from '../../domain/modes/planner';
import { compareWithHistory, type RoundComparison } from '../../domain/stats/aggregate';
import type { RoundRecord } from '../../domain/stats/records';
import { ACHIEVEMENTS } from '../../domain/motivation/achievements';
import type { DecisionSummary, Repository, SessionSummary, StoredSession } from '../../data/repository';
import { newId } from '../../data/sql';

export interface SessionRuntime {
  sessionId: string;
  config: SessionConfig;
  startedAt: number;
  records: RoundRecord[];
  outcomes: RoundOutcome[];
  progress: Partial<Record<CategoryId, CategoryProgress>>;
  /** Tiempo acumulado de las rondas completadas (ms). */
  elapsedMs: number;
  current: PlannedRound | null;
  exercise: Exercise | null;
}

export interface RoundInput {
  response: RecallResponse;
  responseTimeMs: number;
  timedOut: boolean;
  secondaryAnswers: Array<boolean | null>;
  /** Presentación + retención realmente transcurridas (ms). */
  presentationMs: number;
  now?: number;
}

export interface CompletedRound {
  record: RoundRecord;
  exercise: Exercise;
  response: RecallResponse;
  evaluation: Evaluation;
  secondary: SecondaryResult | null;
  decision: AdaptiveDecision | null;
  comparison: RoundComparison;
}

function plan(runtime: Omit<SessionRuntime, 'current' | 'exercise'>): Pick<SessionRuntime, 'current' | 'exercise'> {
  const current = planNextRound(runtime.config, {
    roundIndex: runtime.outcomes.length,
    outcomes: runtime.outcomes,
    progress: runtime.progress,
    elapsedMs: runtime.elapsedMs,
  });
  return { current, exercise: current ? generateExercise(current.spec) : null };
}

export async function startSession(repo: Repository, config: SessionConfig, now = Date.now()): Promise<SessionRuntime> {
  const progress = await repo.getProgress();
  const sessionId = await repo.createSession(config, now);
  const base = { sessionId, config, startedAt: now, records: [], outcomes: [], progress, elapsedMs: 0 };
  return { ...base, ...plan(base) };
}

/** Reconstruye una sesión interrumpida a partir de sus rondas guardadas. */
export async function resumeSession(repo: Repository, stored: StoredSession): Promise<SessionRuntime> {
  const [records, progress] = await Promise.all([repo.roundsOfSession(stored.id), repo.getProgress()]);
  const base = {
    sessionId: stored.id,
    config: stored.config,
    startedAt: stored.startedAt,
    records,
    outcomes: records.map((r) => ({ category: r.category, typeId: r.typeId, level: r.level, accuracy: r.accuracy })),
    progress,
    elapsedMs: records.reduce((a, r) => a + r.durationMs, 0),
  };
  return { ...base, ...plan(base) };
}

function summarizeDecision(d: AdaptiveDecision | null): DecisionSummary | null {
  return d ? { action: d.action, previousLevel: d.previousLevel, nextLevel: d.nextLevel, reasons: d.reasons, speedReason: d.speedReason } : null;
}

/** Evalúa la respuesta, actualiza la dificultad adaptativa y guarda la ronda. */
export async function completeRound(
  repo: Repository,
  runtime: SessionRuntime,
  input: RoundInput,
  history: readonly RoundRecord[],
): Promise<{ runtime: SessionRuntime; completed: CompletedRound }> {
  const { current, exercise } = runtime;
  if (!current || !exercise) throw new Error('No hay ninguna ronda en curso.');
  const now = input.now ?? Date.now();
  const evaluation = evaluateRecall(exercise.recall, input.response);
  const secondary = evaluateSecondary(exercise.steps, input.secondaryAnswers);
  const params = current.spec.params;
  const score = scoreRound(params, evaluation.accuracy, secondary);
  const responseTimeMs = Math.max(0, Math.round(input.responseTimeMs));
  const record: RoundRecord = {
    id: newId('r_'),
    sessionId: runtime.sessionId,
    index: runtime.outcomes.length,
    createdAt: now,
    mode: runtime.config.mode,
    category: current.category,
    typeId: current.spec.typeId,
    level: params.level,
    itemCount: Math.max(evaluation.total, 1),
    exposureMs: params.exposureMs,
    responseTimeMs,
    responseLimitMs: params.responseTimeLimitMs,
    timedOut: input.timedOut,
    accuracy: evaluation.accuracy,
    correct: evaluation.correct,
    errors: evaluation.errors,
    misplaced: evaluation.misplaced,
    omitted: evaluation.omitted,
    intrusions: evaluation.intrusions,
    total: evaluation.total,
    score,
    secondaryAccuracy: secondary ? secondary.accuracy : null,
    durationMs: Math.max(0, Math.round(input.presentationMs)) + responseTimeMs,
    adaptive: current.adaptive,
  };

  let decision: AdaptiveDecision | null = null;
  const progress = { ...runtime.progress };
  if (current.adaptive) {
    const prev = progress[current.category] ?? initialProgress(current.category, now);
    decision = applyResult(
      prev,
      {
        level: params.level,
        accuracy: evaluation.accuracy,
        responseTimeMs,
        responseLimitMs: params.responseTimeLimitMs,
        itemCount: record.itemCount,
        timedOut: input.timedOut,
        at: now,
      },
      { autoSpeed: runtime.config.autoSpeed },
    );
    progress[current.category] = decision.progress;
  }

  await repo.saveRound(
    { record, exercise, response: input.response, evaluation, decision: summarizeDecision(decision) },
    decision ? decision.progress : null,
  );

  const next = {
    sessionId: runtime.sessionId,
    config: runtime.config,
    startedAt: runtime.startedAt,
    records: [...runtime.records, record],
    outcomes: [...runtime.outcomes, { category: record.category, typeId: record.typeId, level: record.level, accuracy: record.accuracy }],
    progress,
    elapsedMs: runtime.elapsedMs + record.durationMs,
  };
  return {
    runtime: { ...next, ...plan(next) },
    completed: {
      record,
      exercise,
      response: input.response,
      evaluation,
      secondary,
      decision,
      comparison: compareWithHistory(record, [...history, record]),
    },
  };
}

export interface FinishedSession {
  summary: SessionSummary;
  unlocked: AchievementDef[];
}

/** Cierra la sesión: resumen, desafío diario y logros nuevos. */
export async function finishSession(repo: Repository, runtime: SessionRuntime, now = Date.now()): Promise<FinishedSession> {
  if (runtime.records.length === 0) {
    await repo.discardSession(runtime.sessionId, now);
    return { summary: {}, unlocked: [] };
  }
  const accs = runtime.records.map((r) => r.accuracy);
  const summary: SessionSummary = {
    levelReached: Math.max(...runtime.records.map((r) => r.level)),
  };
  if (runtime.config.mode === 'assessment') summary.assessmentIndex = assessmentIndex(accs);
  if (runtime.config.mode === 'endurance') summary.enduranceTrend = enduranceTrend(accs);

  const complete = runtime.current === null;
  if (runtime.config.mode === 'daily' && complete && runtime.config.dateKey) {
    await repo.completeDaily(runtime.config.dateKey, runtime.sessionId, accs.reduce((a, b) => a + b, 0) / accs.length, now);
  }
  // Una sesión de evaluación incompleta no es comparable: se marca abandonada.
  const status = runtime.config.mode === 'assessment' && !complete ? 'abandoned' : 'completed';
  await repo.finishSession(runtime.sessionId, status, summary, now);

  const [rounds, sessions, progress, unlockedMap, daily] = await Promise.all([
    repo.allRounds(),
    repo.allSessions(),
    repo.getProgress(),
    repo.unlockedAchievements(),
    repo.dailyHistory(),
  ]);
  const unlocked = newlyUnlocked({ rounds, sessions, progress, dailyCompleted: daily.length, now }, new Set(unlockedMap.keys()));
  if (unlocked.length) {
    await repo.unlockAchievements(unlocked.map((a) => a.id), now);
    summary.unlockedAchievements = unlocked.map((a) => a.id);
    await repo.finishSession(runtime.sessionId, status, summary, now);
  }
  return { summary, unlocked };
}

export function achievementById(id: string): AchievementDef | undefined {
  return ACHIEVEMENTS.find((a) => a.id === id);
}
