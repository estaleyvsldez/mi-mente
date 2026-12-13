/**
 * Base de datos para la versión web (navegador o artefacto).
 *
 * expo-sqlite en web necesita SharedArrayBuffer, que no existe en páginas sin aislamiento
 * entre orígenes (como un artefacto incrustado). Aquí se usa sql.js (SQLite compilado a
 * WebAssembly, incluido en el propio JavaScript) en memoria, y la base de datos completa se
 * guarda en IndexedDB tras cada escritura. Si IndexedDB no está disponible, los datos duran
 * solo mientras la página está abierta y se avisa en consola.
 *
 * Metro elige este archivo en web y `database.ts` en iOS: la app nativa no incluye sql.js.
 */
import initSqlJs from 'sql.js/dist/sql-wasm-inline.js';
import type { Database, SqlValue as SqlJsValue } from 'sql.js';
import { migrate } from './migrations';
import { Repository } from './repository';
import type { SqlDatabase, SqlValue } from './sql';

export const DATABASE_NAME = 'neuromemory.db';
const IDB_NAME = 'neuromemory';
const IDB_STORE = 'files';

function idb(): Promise<IDBDatabase | null> {
  return new Promise((resolve) => {
    try {
      const req = indexedDB.open(IDB_NAME, 1);
      req.onupgradeneeded = () => req.result.createObjectStore(IDB_STORE);
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

function idbGet(store: IDBDatabase): Promise<Uint8Array | null> {
  return new Promise((resolve) => {
    const req = store.transaction(IDB_STORE, 'readonly').objectStore(IDB_STORE).get(DATABASE_NAME);
    req.onsuccess = () => resolve(req.result instanceof Uint8Array ? req.result : null);
    req.onerror = () => resolve(null);
  });
}

function idbPut(store: IDBDatabase, bytes: Uint8Array): Promise<void> {
  return new Promise((resolve, reject) => {
    const tx = store.transaction(IDB_STORE, 'readwrite');
    tx.objectStore(IDB_STORE).put(bytes, DATABASE_NAME);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function openRepository(): Promise<Repository> {
  const SQL = await initSqlJs();
  const store = await idb();
  if (!store) console.warn('NeuroMemory: IndexedDB no disponible; los datos no se conservarán al cerrar la página.');
  const saved = store ? await idbGet(store) : null;
  const native: Database = saved ? new SQL.Database(saved) : new SQL.Database();

  // Guardado: una copia completa tras cada escritura, agrupando las que llegan seguidas.
  let inTransaction = false;
  let timer: ReturnType<typeof setTimeout> | null = null;
  const flush = async () => {
    timer = null;
    if (store && !inTransaction) await idbPut(store, native.export()).catch((e) => console.warn('NeuroMemory: no se pudo guardar', e));
  };
  const scheduleSave = () => {
    if (!store || timer) return;
    timer = setTimeout(flush, 150);
  };
  if (typeof window !== 'undefined') {
    window.addEventListener('pagehide', () => void flush());
    document.addEventListener('visibilitychange', () => document.visibilityState === 'hidden' && void flush());
  }

  const toParams = (params: SqlValue[]) => params as SqlJsValue[];
  const all = <T>(source: string, params: SqlValue[]): T[] => {
    const stmt = native.prepare(source);
    try {
      stmt.bind(toParams(params));
      const rows: T[] = [];
      while (stmt.step()) rows.push(stmt.getAsObject() as T);
      return rows;
    } finally {
      stmt.free();
    }
  };

  const db: SqlDatabase = {
    async execAsync(source) {
      native.exec(source);
      scheduleSave();
    },
    async runAsync(source, params) {
      native.run(source, toParams(params));
      const changes = native.getRowsModified();
      const last = all<{ id: number }>('SELECT last_insert_rowid() AS id', [])[0]?.id ?? 0;
      scheduleSave();
      return { changes, lastInsertRowId: last };
    },
    async getAllAsync(source, params) {
      return all(source, params);
    },
    async getFirstAsync(source, params) {
      return all<never>(source, params)[0] ?? null;
    },
    async withTransactionAsync(task) {
      native.exec('BEGIN');
      inTransaction = true;
      try {
        await task();
        native.exec('COMMIT');
      } catch (e) {
        native.exec('ROLLBACK');
        throw e;
      } finally {
        inTransaction = false;
        scheduleSave();
      }
    },
  };
  await migrate(db);
  await flush();
  return new Repository(db);
}
