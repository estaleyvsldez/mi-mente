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
 *
 * Copia en la nube (solo en el artefacto): si la página carga `nm-cloud.js`, este expone
 * `globalThis.__nmCloud`, que guarda la base de datos en la capacidad `db` del artefacto. Al
 * abrir se usa la copia más reciente (navegador o nube, por marca de tiempo); la nube solo se
 * escribe después de haberla leído, para no pisar nunca un progreso guardado en otro dispositivo.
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

function idbRead<T>(store: IDBDatabase, key: string, accept: (v: unknown) => v is T, fallback: T): Promise<T> {
  return new Promise((resolve) => {
    try {
      const req = store.transaction(IDB_STORE, 'readonly').objectStore(IDB_STORE).get(key);
      req.onsuccess = () => resolve(accept(req.result) ? req.result : fallback);
      req.onerror = () => resolve(fallback);
    } catch {
      resolve(fallback);
    }
  });
}
const isBytes = (v: unknown): v is Uint8Array => v instanceof Uint8Array;
const isNumber = (v: unknown): v is number => typeof v === 'number';

function idbPut(store: IDBDatabase, bytes: Uint8Array, ts: number): Promise<void> {
  return new Promise((resolve, reject) => {
    const tx = store.transaction(IDB_STORE, 'readwrite');
    tx.objectStore(IDB_STORE).put(bytes, DATABASE_NAME);
    tx.objectStore(IDB_STORE).put(ts, `${DATABASE_NAME}.ts`);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

/** Copia guardada: bytes de la base de datos y momento de la última escritura. */
interface Snapshot {
  bytes: Uint8Array | null;
  ts: number;
}
/** API que expone `nm-cloud.js` en el artefacto. `null` = no se pudo leer. */
interface CloudBackup {
  load(timeoutMs: number): Promise<Snapshot | null>;
  loadLate(): Promise<Snapshot | null>;
  save(bytes: Uint8Array, ts: number): void;
}
const cloudBackup = (): CloudBackup | null => (globalThis as { __nmCloud?: CloudBackup }).__nmCloud ?? null;

export async function openRepository(): Promise<Repository> {
  const SQL = await initSqlJs();
  const store = await idb();
  const cloud = cloudBackup();
  if (!store)
    console.warn(
      cloud
        ? 'NeuroMemory: IndexedDB no disponible; se usará solo la copia en la nube.'
        : 'NeuroMemory: IndexedDB no disponible; los datos no se conservarán al cerrar la página.',
    );
  const local: Snapshot = store
    ? { bytes: await idbRead(store, DATABASE_NAME, isBytes, null), ts: await idbRead(store, `${DATABASE_NAME}.ts`, isNumber, 0) }
    : { bytes: null, ts: 0 };
  const remote = cloud ? await cloud.load(12000) : null;
  const start = remote?.bytes && remote.ts >= local.ts ? remote : local;

  const fromBytes = (bytes: Uint8Array | null): Database => {
    try {
      return bytes ? new SQL.Database(bytes) : new SQL.Database();
    } catch (e) {
      console.warn('NeuroMemory: copia dañada, se empieza de cero', e);
      return new SQL.Database();
    }
  };
  let native = fromBytes(start.bytes);
  let lastWrite = start.ts;
  const openedAt = start.ts;
  let ready = false; // migraciones aplicadas
  let changedSinceReady = false;

  // Guardado: una copia completa tras cada escritura, agrupando las que llegan seguidas.
  let inTransaction = false;
  let timer: ReturnType<typeof setTimeout> | null = null;
  let cloudTimer: ReturnType<typeof setTimeout> | null = null;
  const flush = async () => {
    timer = null;
    if (store && !inTransaction) await idbPut(store, native.export(), lastWrite).catch((e) => console.warn('NeuroMemory: no se pudo guardar', e));
  };
  const flushCloud = () => {
    if (cloudTimer) clearTimeout(cloudTimer);
    cloudTimer = null;
    if (cloud && !inTransaction) cloud.save(native.export(), lastWrite);
  };
  const scheduleSave = () => {
    lastWrite = Date.now();
    if (ready) changedSinceReady = true;
    if (store && !timer) timer = setTimeout(flush, 150);
    if (cloud) {
      if (cloudTimer) clearTimeout(cloudTimer);
      cloudTimer = setTimeout(flushCloud, 1500);
    }
  };
  if (typeof window !== 'undefined') {
    window.addEventListener('pagehide', () => {
      void flush();
      flushCloud();
    });
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'hidden') {
        void flush();
        flushCloud();
      }
    });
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
  ready = true;
  flushCloud();

  // Si la nube no respondió a tiempo, se lee más tarde y se adopta su copia solo si es más reciente.
  if (cloud && !remote) {
    void cloud.loadLate().then((late) => {
      if (!late) return;
      if (late.bytes && late.ts > (changedSinceReady ? lastWrite : openedAt) && !inTransaction) {
        try {
          const next = new SQL.Database(late.bytes);
          const previous = native;
          native = next;
          lastWrite = late.ts;
          try {
            previous.close();
          } catch {
            // ya cerrada
          }
          void flush();
        } catch (e) {
          console.warn('NeuroMemory: copia en la nube ilegible', e);
        }
      }
      flushCloud();
    });
  }
  return new Repository(db);
}
