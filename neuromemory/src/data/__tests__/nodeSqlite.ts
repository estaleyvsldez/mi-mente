import Database from 'better-sqlite3';
import type { SqlDatabase, SqlValue } from '../sql';

/** Adaptador de better-sqlite3 a la interfaz SqlDatabase (solo para pruebas en Node). */
export function openNodeDatabase(path = ':memory:'): SqlDatabase & { close(): void } {
  const db = new Database(path);
  let depth = 0;
  return {
    async execAsync(source) {
      db.exec(source);
    },
    async runAsync(source, params: SqlValue[]) {
      const r = db.prepare(source).run(...params);
      return { changes: r.changes, lastInsertRowId: Number(r.lastInsertRowid) };
    },
    async getAllAsync<T>(source: string, params: SqlValue[]) {
      const stmt = db.prepare(source);
      return (stmt.reader ? stmt.all(...params) : (stmt.run(...params), [])) as T[];
    },
    async getFirstAsync<T>(source: string, params: SqlValue[]) {
      const stmt = db.prepare(source);
      return ((stmt.reader ? stmt.get(...params) : undefined) ?? null) as T | null;
    },
    async withTransactionAsync(task) {
      // Misma semántica que expo-sqlite: BEGIN/COMMIT y ROLLBACK si falla.
      if (depth > 0) return task();
      depth++;
      db.exec('BEGIN');
      try {
        await task();
        db.exec('COMMIT');
      } catch (e) {
        db.exec('ROLLBACK');
        throw e;
      } finally {
        depth--;
      }
    },
    close() {
      db.close();
    },
  };
}
