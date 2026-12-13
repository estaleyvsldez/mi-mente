import * as SQLite from 'expo-sqlite';
import { migrate } from './migrations';
import { Repository } from './repository';
import type { SqlDatabase } from './sql';

export const DATABASE_NAME = 'neuromemory.db';

/** Abre (o crea) la base de datos local y aplica las migraciones pendientes. */
export async function openRepository(): Promise<Repository> {
  const native = await SQLite.openDatabaseAsync(DATABASE_NAME);
  await native.execAsync('PRAGMA journal_mode = WAL;');
  const db: SqlDatabase = {
    execAsync: (source) => native.execAsync(source),
    runAsync: (source, params) => native.runAsync(source, params),
    getAllAsync: (source, params) => native.getAllAsync(source, params),
    getFirstAsync: (source, params) => native.getFirstAsync(source, params),
    withTransactionAsync: (task) => native.withTransactionAsync(task),
  };
  await migrate(db);
  return new Repository(db);
}
