import type { CategoryId, ExerciseTypeId, ModeId } from '../core/types';

/** Ronda persistida (una fila de la tabla `rounds`). */
export interface RoundRecord {
  id: string;
  sessionId: string;
  index: number;
  createdAt: number;
  mode: ModeId;
  category: CategoryId;
  typeId: ExerciseTypeId;
  level: number;
  itemCount: number;
  exposureMs: number;
  responseTimeMs: number;
  responseLimitMs: number | null;
  timedOut: boolean;
  accuracy: number;
  correct: number;
  errors: number;
  misplaced: number;
  omitted: number;
  intrusions: number;
  total: number;
  score: number;
  secondaryAccuracy: number | null;
  /** Duración total de la ronda: presentación + retención + respuesta (ms). */
  durationMs: number;
  adaptive: boolean;
}

export type SessionStatus = 'active' | 'completed' | 'abandoned';

export interface SessionRecord {
  id: string;
  mode: ModeId;
  category: CategoryId | null;
  startedAt: number;
  endedAt: number | null;
  status: SessionStatus;
  roundsCompleted: number;
  accuracy: number;
  score: number;
  durationMs: number;
  /** Nivel máximo alcanzado durante la sesión. */
  maxLevel: number;
}
