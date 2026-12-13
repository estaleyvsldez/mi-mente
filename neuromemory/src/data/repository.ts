import type { CategoryId, Evaluation, Exercise, ModeId, RecallResponse } from '../domain/core/types';
import { CATEGORY_IDS } from '../domain/core/types';
import type { CategoryProgress, RecentResult } from '../domain/difficulty/adaptive';
import { clampLevel } from '../domain/difficulty/levels';
import type { SessionConfig } from '../domain/modes/planner';
import { DEFAULT_SETTINGS, sanitizeSettings, validateCustomList, type AppSettings, type CustomList, type CustomListKind } from '../domain/settings';
import type { RoundRecord, SessionRecord, SessionStatus } from '../domain/stats/records';
import { newId, type SqlDatabase, type SqlValue } from './sql';

// ---------------------------------------------------------------------------
// Tipos persistidos
// ---------------------------------------------------------------------------

export interface DecisionSummary {
  action: 'promote' | 'hold' | 'demote';
  previousLevel: number;
  nextLevel: number;
  reasons: string[];
  speedReason: string | null;
}

export interface SessionSummary {
  assessmentIndex?: number;
  enduranceTrend?: { firstHalf: number; secondHalf: number; delta: number } | null;
  levelReached?: number;
  unlockedAchievements?: string[];
}

export interface RoundDetail {
  record: RoundRecord;
  exercise: Exercise;
  response: RecallResponse;
  evaluation: Evaluation;
  decision: DecisionSummary | null;
}

export interface StoredSession extends SessionRecord {
  config: SessionConfig;
  summary: SessionSummary | null;
}

export interface Preset {
  id: string;
  name: string;
  config: SessionConfig;
  createdAt: number;
  updatedAt: number;
}

export class ValidationError extends Error {
  constructor(public readonly errors: string[]) {
    super(errors.join(' '));
    this.name = 'ValidationError';
  }
}

/** JSON.parse defensivo: una fila corrupta no debe romper la app. */
function parseJson<T>(text: string | null | undefined, fallback: T): T {
  if (!text) return fallback;
  try {
    return JSON.parse(text) as T;
  } catch {
    return fallback;
  }
}

// ---------------------------------------------------------------------------
// Mapeo de filas
// ---------------------------------------------------------------------------

interface SessionRow {
  id: string;
  mode: string;
  category: string | null;
  started_at: number;
  ended_at: number | null;
  status: SessionStatus;
  rounds_completed: number;
  accuracy: number;
  score: number;
  duration_ms: number;
  max_level: number;
  config_json: string;
  summary_json: string | null;
}

function toSession(r: SessionRow): StoredSession {
  return {
    id: r.id,
    mode: r.mode as ModeId,
    category: (r.category as CategoryId) ?? null,
    startedAt: r.started_at,
    endedAt: r.ended_at,
    status: r.status,
    roundsCompleted: r.rounds_completed,
    accuracy: r.accuracy,
    score: r.score,
    durationMs: r.duration_ms,
    maxLevel: r.max_level,
    config: parseJson<SessionConfig>(r.config_json, {} as SessionConfig),
    summary: parseJson<SessionSummary | null>(r.summary_json, null),
  };
}

interface RoundRow {
  id: string;
  session_id: string;
  idx: number;
  created_at: number;
  mode: string;
  category: string;
  type_id: string;
  level: number;
  item_count: number;
  exposure_ms: number;
  response_time_ms: number;
  response_limit_ms: number | null;
  timed_out: number;
  accuracy: number;
  correct: number;
  errors: number;
  misplaced: number;
  omitted: number;
  intrusions: number;
  total: number;
  score: number;
  secondary_accuracy: number | null;
  duration_ms: number;
  adaptive: number;
}

const ROUND_COLUMNS =
  'id, session_id, idx, created_at, mode, category, type_id, level, item_count, exposure_ms, response_time_ms, response_limit_ms, timed_out, accuracy, correct, errors, misplaced, omitted, intrusions, total, score, secondary_accuracy, duration_ms, adaptive';

function toRound(r: RoundRow): RoundRecord {
  return {
    id: r.id,
    sessionId: r.session_id,
    index: r.idx,
    createdAt: r.created_at,
    mode: r.mode as ModeId,
    category: r.category as CategoryId,
    typeId: r.type_id as RoundRecord['typeId'],
    level: r.level,
    itemCount: r.item_count,
    exposureMs: r.exposure_ms,
    responseTimeMs: r.response_time_ms,
    responseLimitMs: r.response_limit_ms,
    timedOut: r.timed_out === 1,
    accuracy: r.accuracy,
    correct: r.correct,
    errors: r.errors,
    misplaced: r.misplaced,
    omitted: r.omitted,
    intrusions: r.intrusions,
    total: r.total,
    score: r.score,
    secondaryAccuracy: r.secondary_accuracy,
    durationMs: r.duration_ms,
    adaptive: r.adaptive === 1,
  };
}

function validateRound(r: RoundRecord): void {
  const errors: string[] = [];
  if (!(r.accuracy >= 0 && r.accuracy <= 1)) errors.push('Precisión fuera de rango.');
  if (!Number.isFinite(r.responseTimeMs) || r.responseTimeMs < 0) errors.push('Tiempo de respuesta inválido.');
  if (!Number.isFinite(r.durationMs) || r.durationMs < 0) errors.push('Duración inválida.');
  if (!CATEGORY_IDS.includes(r.category)) errors.push('Categoría desconocida.');
  if (r.total < 0 || r.correct < 0 || r.correct > r.total + r.intrusions) errors.push('Recuento de aciertos inválido.');
  if (r.score < 0 || !Number.isFinite(r.score)) errors.push('Puntuación inválida.');
  if (errors.length) throw new ValidationError(errors);
}

// ---------------------------------------------------------------------------
// Repositorio
// ---------------------------------------------------------------------------

export interface HistoryFilter {
  category?: CategoryId | null;
  mode?: ModeId | null;
  limit?: number;
  offset?: number;
}

export class Repository {
  constructor(private readonly db: SqlDatabase) {}

  // --- Sesiones --------------------------------------------------------------

  async createSession(config: SessionConfig, now = Date.now()): Promise<string> {
    const id = newId('s_');
    await this.db.runAsync(`INSERT INTO sessions (id, mode, category, started_at, status, config_json, updated_at) VALUES (?, ?, ?, ?, 'active', ?, ?)`, [
      id,
      config.mode,
      config.category,
      now,
      JSON.stringify(config),
      now,
    ]);
    return id;
  }

  async getSession(id: string): Promise<StoredSession | null> {
    const row = await this.db.getFirstAsync<SessionRow>('SELECT * FROM sessions WHERE id = ?', [id]);
    return row ? toSession(row) : null;
  }

  async getActiveSession(): Promise<StoredSession | null> {
    const row = await this.db.getFirstAsync<SessionRow>(`SELECT * FROM sessions WHERE status = 'active' ORDER BY started_at DESC LIMIT 1`, []);
    return row ? toSession(row) : null;
  }

  /** Recalcula los totales de la sesión a partir de sus rondas guardadas. */
  private async refreshSessionTotals(sessionId: string, now: number): Promise<void> {
    await this.db.runAsync(
      `UPDATE sessions SET
         rounds_completed = (SELECT COUNT(*) FROM rounds WHERE session_id = ?),
         accuracy = COALESCE((SELECT AVG(accuracy) FROM rounds WHERE session_id = ?), 0),
         score = COALESCE((SELECT SUM(score) FROM rounds WHERE session_id = ?), 0),
         duration_ms = COALESCE((SELECT SUM(duration_ms) FROM rounds WHERE session_id = ?), 0),
         max_level = COALESCE((SELECT MAX(level) FROM rounds WHERE session_id = ?), 1),
         updated_at = ?
       WHERE id = ?`,
      [sessionId, sessionId, sessionId, sessionId, sessionId, now, sessionId],
    );
  }

  async finishSession(id: string, status: Exclude<SessionStatus, 'active'>, summary: SessionSummary | null, now = Date.now()): Promise<void> {
    await this.refreshSessionTotals(id, now);
    await this.db.runAsync(`UPDATE sessions SET status = ?, ended_at = ?, summary_json = ?, updated_at = ? WHERE id = ?`, [
      status,
      now,
      summary ? JSON.stringify(summary) : null,
      now,
      id,
    ]);
  }

  /** Sesiones sin rondas se eliminan al descartarlas (no aportan historial). */
  async discardSession(id: string, now = Date.now()): Promise<void> {
    const row = await this.db.getFirstAsync<{ n: number }>('SELECT COUNT(*) AS n FROM rounds WHERE session_id = ?', [id]);
    if (!row || row.n === 0) {
      await this.db.runAsync('DELETE FROM sessions WHERE id = ?', [id]);
    } else {
      await this.finishSession(id, 'abandoned', null, now);
    }
  }

  async listSessions(filter: HistoryFilter = {}): Promise<StoredSession[]> {
    const where = [`status != 'active'`];
    const params: SqlValue[] = [];
    if (filter.category) {
      where.push('(category = ? OR id IN (SELECT session_id FROM rounds WHERE category = ?))');
      params.push(filter.category, filter.category);
    }
    if (filter.mode) {
      where.push('mode = ?');
      params.push(filter.mode);
    }
    params.push(filter.limit ?? 50, filter.offset ?? 0);
    const rows = await this.db.getAllAsync<SessionRow>(`SELECT * FROM sessions WHERE ${where.join(' AND ')} ORDER BY started_at DESC LIMIT ? OFFSET ?`, params);
    return rows.map(toSession);
  }

  async allSessions(): Promise<StoredSession[]> {
    const rows = await this.db.getAllAsync<SessionRow>('SELECT * FROM sessions ORDER BY started_at ASC', []);
    return rows.map(toSession);
  }

  // --- Rondas ----------------------------------------------------------------

  /**
   * Guarda una ronda y actualiza los totales de su sesión y, si procede, el
   * progreso de la categoría, todo en una única transacción.
   */
  async saveRound(detail: Omit<RoundDetail, 'record'> & { record: RoundRecord }, progress: CategoryProgress | null): Promise<void> {
    validateRound(detail.record);
    const r = detail.record;
    await this.db.withTransactionAsync(async () => {
      await this.db.runAsync(
        `INSERT INTO rounds (${ROUND_COLUMNS}, exercise_json, response_json, evaluation_json, decision_json)
         VALUES (${Array(28).fill('?').join(', ')})`,
        [
          r.id,
          r.sessionId,
          r.index,
          r.createdAt,
          r.mode,
          r.category,
          r.typeId,
          r.level,
          r.itemCount,
          r.exposureMs,
          Math.round(r.responseTimeMs),
          r.responseLimitMs,
          r.timedOut ? 1 : 0,
          r.accuracy,
          r.correct,
          r.errors,
          r.misplaced,
          r.omitted,
          r.intrusions,
          r.total,
          r.score,
          r.secondaryAccuracy,
          Math.round(r.durationMs),
          r.adaptive ? 1 : 0,
          JSON.stringify(detail.exercise),
          JSON.stringify(detail.response),
          JSON.stringify(detail.evaluation),
          detail.decision ? JSON.stringify(detail.decision) : null,
        ],
      );
      await this.refreshSessionTotals(r.sessionId, r.createdAt);
      if (progress) await this.saveProgress(progress);
    });
  }

  async roundsOfSession(sessionId: string): Promise<RoundRecord[]> {
    const rows = await this.db.getAllAsync<RoundRow>(`SELECT ${ROUND_COLUMNS} FROM rounds WHERE session_id = ? ORDER BY idx ASC`, [sessionId]);
    return rows.map(toRound);
  }

  async allRounds(since = 0): Promise<RoundRecord[]> {
    const rows = await this.db.getAllAsync<RoundRow>(`SELECT ${ROUND_COLUMNS} FROM rounds WHERE created_at >= ? ORDER BY created_at ASC`, [since]);
    return rows.map(toRound);
  }

  async roundDetail(id: string): Promise<RoundDetail | null> {
    const row = await this.db.getFirstAsync<RoundRow & { exercise_json: string; response_json: string; evaluation_json: string; decision_json: string | null }>(
      'SELECT * FROM rounds WHERE id = ?',
      [id],
    );
    if (!row) return null;
    return {
      record: toRound(row),
      exercise: parseJson<Exercise>(row.exercise_json, null as unknown as Exercise),
      response: parseJson<RecallResponse>(row.response_json, null as unknown as RecallResponse),
      evaluation: parseJson<Evaluation>(row.evaluation_json, null as unknown as Evaluation),
      decision: parseJson<DecisionSummary | null>(row.decision_json, null),
    };
  }

  // --- Progreso por categoría -------------------------------------------------

  async getProgress(): Promise<Partial<Record<CategoryId, CategoryProgress>>> {
    const rows = await this.db.getAllAsync<{
      category: string;
      level: number;
      max_level: number;
      speed_factor: number;
      recent_json: string;
      updated_at: number;
    }>('SELECT * FROM category_progress', []);
    const result: Partial<Record<CategoryId, CategoryProgress>> = {};
    for (const r of rows) {
      if (!CATEGORY_IDS.includes(r.category as CategoryId)) continue;
      result[r.category as CategoryId] = {
        category: r.category as CategoryId,
        level: clampLevel(r.level),
        maxLevel: clampLevel(r.max_level),
        speedFactor: Number.isFinite(r.speed_factor) && r.speed_factor > 0 ? r.speed_factor : 1,
        recent: parseJson<RecentResult[]>(r.recent_json, []),
        updatedAt: r.updated_at,
      };
    }
    return result;
  }

  async saveProgress(p: CategoryProgress): Promise<void> {
    await this.db.runAsync(
      `INSERT INTO category_progress (category, level, max_level, speed_factor, recent_json, updated_at) VALUES (?, ?, ?, ?, ?, ?)
       ON CONFLICT(category) DO UPDATE SET level = excluded.level, max_level = excluded.max_level, speed_factor = excluded.speed_factor,
         recent_json = excluded.recent_json, updated_at = excluded.updated_at`,
      [p.category, clampLevel(p.level), clampLevel(p.maxLevel), p.speedFactor, JSON.stringify(p.recent), p.updatedAt],
    );
  }

  async resetProgress(category: CategoryId): Promise<void> {
    await this.db.runAsync('DELETE FROM category_progress WHERE category = ?', [category]);
  }

  // --- Listas personalizadas --------------------------------------------------

  async listCustomLists(kind?: CustomListKind): Promise<CustomList[]> {
    const rows = await this.db.getAllAsync<{ id: string; name: string; kind: CustomListKind; items_json: string; created_at: number; updated_at: number }>(
      kind ? 'SELECT * FROM custom_lists WHERE kind = ? ORDER BY updated_at DESC' : 'SELECT * FROM custom_lists ORDER BY updated_at DESC',
      kind ? [kind] : [],
    );
    return rows.map((r) => ({
      id: r.id,
      name: r.name,
      kind: r.kind,
      items: parseJson<string[]>(r.items_json, []),
      createdAt: r.created_at,
      updatedAt: r.updated_at,
    }));
  }

  async getCustomList(id: string): Promise<CustomList | null> {
    const all = await this.listCustomLists();
    return all.find((l) => l.id === id) ?? null;
  }

  async saveCustomList(input: { id?: string; name: string; kind: CustomListKind; items: string[] }, now = Date.now()): Promise<string> {
    const v = validateCustomList(input.kind, input.name, input.items);
    if (!v.ok) throw new ValidationError(v.errors);
    const name = input.name.trim();
    if (input.id) {
      await this.db.runAsync('UPDATE custom_lists SET name = ?, kind = ?, items_json = ?, updated_at = ? WHERE id = ?', [
        name,
        input.kind,
        JSON.stringify(v.items),
        now,
        input.id,
      ]);
      return input.id;
    }
    const id = newId('l_');
    await this.db.runAsync('INSERT INTO custom_lists (id, name, kind, items_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)', [
      id,
      name,
      input.kind,
      JSON.stringify(v.items),
      now,
      now,
    ]);
    return id;
  }

  async deleteCustomList(id: string): Promise<void> {
    await this.db.runAsync('DELETE FROM custom_lists WHERE id = ?', [id]);
  }

  // --- Ejercicios guardados (presets) ----------------------------------------

  async listPresets(): Promise<Preset[]> {
    const rows = await this.db.getAllAsync<{ id: string; name: string; config_json: string; created_at: number; updated_at: number }>(
      'SELECT * FROM presets ORDER BY updated_at DESC',
      [],
    );
    return rows.map((r) => ({
      id: r.id,
      name: r.name,
      config: parseJson<SessionConfig>(r.config_json, {} as SessionConfig),
      createdAt: r.created_at,
      updatedAt: r.updated_at,
    }));
  }

  async savePreset(name: string, config: SessionConfig, now = Date.now()): Promise<string> {
    const clean = name.trim();
    if (!clean) throw new ValidationError(['Ponle un nombre al ejercicio.']);
    if (clean.length > 40) throw new ValidationError(['El nombre no puede superar 40 caracteres.']);
    const id = newId('p_');
    await this.db.runAsync('INSERT INTO presets (id, name, config_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)', [
      id,
      clean,
      JSON.stringify(config),
      now,
      now,
    ]);
    return id;
  }

  async deletePreset(id: string): Promise<void> {
    await this.db.runAsync('DELETE FROM presets WHERE id = ?', [id]);
  }

  // --- Logros y desafío diario ------------------------------------------------

  async unlockedAchievements(): Promise<Map<string, number>> {
    const rows = await this.db.getAllAsync<{ id: string; unlocked_at: number }>('SELECT * FROM achievements', []);
    return new Map(rows.map((r) => [r.id, r.unlocked_at]));
  }

  async unlockAchievements(ids: string[], now = Date.now()): Promise<void> {
    for (const id of ids) {
      await this.db.runAsync('INSERT OR IGNORE INTO achievements (id, unlocked_at) VALUES (?, ?)', [id, now]);
    }
  }

  async completeDaily(dateKey: string, sessionId: string, accuracy: number, now = Date.now()): Promise<void> {
    await this.db.runAsync(
      `INSERT INTO daily_challenges (date_key, session_id, completed_at, accuracy) VALUES (?, ?, ?, ?)
       ON CONFLICT(date_key) DO UPDATE SET accuracy = MAX(accuracy, excluded.accuracy)`,
      [dateKey, sessionId, now, accuracy],
    );
  }

  async dailyHistory(): Promise<Array<{ dateKey: string; accuracy: number; completedAt: number }>> {
    const rows = await this.db.getAllAsync<{ date_key: string; accuracy: number; completed_at: number }>(
      'SELECT * FROM daily_challenges ORDER BY date_key DESC',
      [],
    );
    return rows.map((r) => ({ dateKey: r.date_key, accuracy: r.accuracy, completedAt: r.completed_at }));
  }

  // --- Ajustes ---------------------------------------------------------------

  async getSettings(): Promise<AppSettings> {
    const row = await this.db.getFirstAsync<{ value_json: string }>(`SELECT value_json FROM settings WHERE key = 'app'`, []);
    return row ? sanitizeSettings(parseJson(row.value_json, DEFAULT_SETTINGS)) : { ...DEFAULT_SETTINGS };
  }

  async saveSettings(settings: AppSettings): Promise<AppSettings> {
    const clean = sanitizeSettings(settings);
    await this.db.runAsync(`INSERT INTO settings (key, value_json) VALUES ('app', ?) ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json`, [
      JSON.stringify(clean),
    ]);
    return clean;
  }

  // --- Datos personales -------------------------------------------------------

  /** Exportación completa (copia de seguridad legible en JSON). */
  async exportAll(): Promise<Record<string, unknown>> {
    const tables = ['sessions', 'rounds', 'category_progress', 'custom_lists', 'presets', 'achievements', 'daily_challenges', 'settings'];
    const data: Record<string, unknown> = { app: 'NeuroMemory', exportedAt: new Date().toISOString(), schemaVersion: 1 };
    for (const t of tables) data[t] = await this.db.getAllAsync(`SELECT * FROM ${t}`, []);
    return data;
  }

  /** Borra todos los datos del usuario (conserva el esquema). */
  async deleteAll(): Promise<void> {
    await this.db.withTransactionAsync(async () => {
      for (const t of ['rounds', 'sessions', 'category_progress', 'custom_lists', 'presets', 'achievements', 'daily_challenges', 'settings']) {
        await this.db.execAsync(`DELETE FROM ${t}`);
      }
    });
  }
}
