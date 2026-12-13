import type { SqlDatabase } from './sql';

/**
 * Migraciones versionadas con PRAGMA user_version. Cada migración se aplica una
 * sola vez y dentro de una transacción. Para evolucionar el esquema (p. ej. para
 * sincronización en la nube) se añade una nueva entrada al final: nunca se editan
 * las existentes.
 */
export const MIGRATIONS: ReadonlyArray<{ version: number; sql: string }> = [
  {
    version: 1,
    sql: `
      CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY NOT NULL,
        mode TEXT NOT NULL,
        category TEXT,
        started_at INTEGER NOT NULL,
        ended_at INTEGER,
        status TEXT NOT NULL CHECK (status IN ('active','completed','abandoned')),
        rounds_completed INTEGER NOT NULL DEFAULT 0,
        accuracy REAL NOT NULL DEFAULT 0,
        score INTEGER NOT NULL DEFAULT 0,
        duration_ms INTEGER NOT NULL DEFAULT 0,
        max_level INTEGER NOT NULL DEFAULT 1,
        config_json TEXT NOT NULL,
        summary_json TEXT,
        updated_at INTEGER NOT NULL
      );
      CREATE INDEX IF NOT EXISTS idx_sessions_started ON sessions(started_at);
      CREATE INDEX IF NOT EXISTS idx_sessions_status ON sessions(status);

      CREATE TABLE IF NOT EXISTS rounds (
        id TEXT PRIMARY KEY NOT NULL,
        session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
        idx INTEGER NOT NULL,
        created_at INTEGER NOT NULL,
        mode TEXT NOT NULL,
        category TEXT NOT NULL,
        type_id TEXT NOT NULL,
        level INTEGER NOT NULL,
        item_count INTEGER NOT NULL,
        exposure_ms INTEGER NOT NULL,
        response_time_ms INTEGER NOT NULL,
        response_limit_ms INTEGER,
        timed_out INTEGER NOT NULL,
        accuracy REAL NOT NULL CHECK (accuracy >= 0 AND accuracy <= 1),
        correct INTEGER NOT NULL,
        errors INTEGER NOT NULL,
        misplaced INTEGER NOT NULL,
        omitted INTEGER NOT NULL,
        intrusions INTEGER NOT NULL,
        total INTEGER NOT NULL,
        score INTEGER NOT NULL,
        secondary_accuracy REAL,
        duration_ms INTEGER NOT NULL,
        adaptive INTEGER NOT NULL,
        exercise_json TEXT NOT NULL,
        response_json TEXT NOT NULL,
        evaluation_json TEXT NOT NULL,
        decision_json TEXT,
        UNIQUE (session_id, idx)
      );
      CREATE INDEX IF NOT EXISTS idx_rounds_created ON rounds(created_at);
      CREATE INDEX IF NOT EXISTS idx_rounds_category ON rounds(category);
      CREATE INDEX IF NOT EXISTS idx_rounds_type ON rounds(type_id);

      CREATE TABLE IF NOT EXISTS category_progress (
        category TEXT PRIMARY KEY NOT NULL,
        level INTEGER NOT NULL,
        max_level INTEGER NOT NULL,
        speed_factor REAL NOT NULL,
        recent_json TEXT NOT NULL,
        updated_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS custom_lists (
        id TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('numbers','words','phrases')),
        items_json TEXT NOT NULL,
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS presets (
        id TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL,
        config_json TEXT NOT NULL,
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS achievements (
        id TEXT PRIMARY KEY NOT NULL,
        unlocked_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS daily_challenges (
        date_key TEXT PRIMARY KEY NOT NULL,
        session_id TEXT NOT NULL,
        completed_at INTEGER NOT NULL,
        accuracy REAL NOT NULL
      );

      CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY NOT NULL,
        value_json TEXT NOT NULL
      );
    `,
  },
];

export const SCHEMA_VERSION = MIGRATIONS[MIGRATIONS.length - 1].version;

export async function migrate(db: SqlDatabase): Promise<number> {
  await db.execAsync('PRAGMA foreign_keys = ON;');
  const row = await db.getFirstAsync<{ user_version: number }>('PRAGMA user_version', []);
  const current = row?.user_version ?? 0;
  for (const m of MIGRATIONS) {
    if (m.version <= current) continue;
    await db.withTransactionAsync(async () => {
      await db.execAsync(m.sql);
      await db.execAsync(`PRAGMA user_version = ${m.version}`);
    });
  }
  return SCHEMA_VERSION;
}
