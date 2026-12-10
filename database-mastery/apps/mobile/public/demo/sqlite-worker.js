// DATABASE MASTERY demo, fallback engine: real SQLite (sql.js, asm.js build) in a classic Web Worker.
// Used only when PostgreSQL (PGlite) cannot start, for example when the page's host forbids downloading its WebAssembly
// files. sql.js is loaded as a script from the jsDelivr CDN, pinned to one version. Every lab is its own in-memory
// database, so "schemas" here are separate databases and one lab cannot see another's tables.
/* global importScripts, initSqlJs */
importScripts('https://cdn.jsdelivr.net/npm/sql.js@1.12.0/dist/sql-asm.js');

const dbs = new Map();
let current = null;
const engine = initSqlJs();

// SQLite error text -> the SQLSTATE the coach understands. The message itself is SQLite's, unchanged.
function sqlstate(msg) {
  if (/no such column/i.test(msg)) return '42703';
  if (/no such table/i.test(msg)) return '42P01';
  if (/syntax error|incomplete input|unrecognized token/i.test(msg)) return '42601';
  if (/misuse of aggregate|must appear in the GROUP BY/i.test(msg)) return '42803';
  if (/FOREIGN KEY constraint failed/i.test(msg)) return '23503';
  if (/UNIQUE constraint failed/i.test(msg)) return '23505';
  if (/NOT NULL constraint failed/i.test(msg)) return '23502';
  if (/CHECK constraint failed/i.test(msg)) return '23514';
  if (/constraint failed/i.test(msg)) return '23000';
  return null;
}

// The demo's seed scripts start with PostgreSQL schema statements; here they create, drop and select databases.
async function admin(script) {
  const SQL = await engine;
  let rest = script;
  for (;;) {
    rest = rest.replace(/^\s+/, '');
    let m;
    if ((m = /^DROP SCHEMA IF EXISTS "([^"]+)" CASCADE;?/.exec(rest))) {
      dbs.get(m[1])?.close();
      dbs.delete(m[1]);
    } else if ((m = /^CREATE SCHEMA "([^"]+)";/.exec(rest))) {
      dbs.set(m[1], new SQL.Database());
      dbs.get(m[1]).exec('PRAGMA foreign_keys = ON');
    } else if ((m = /^SET search_path TO "([^"]+)";/.exec(rest))) {
      current = m[1];
    } else break;
    rest = rest.slice(m[0].length);
  }
  if (rest.trim()) {
    if (!dbs.has(current)) throw new Error('no lab database selected');
    dbs.get(current).exec(rest);
  }
  return { ok: true };
}

async function run({ schema, sql, maxRows }) {
  await engine;
  const db = dbs.get(schema);
  const t0 = performance.now();
  const ms = () => Math.round((performance.now() - t0) * 10) / 10;
  if (!db) return { ok: false, duration_ms: 0, error: { sqlstate: null, message: 'El laboratorio no existe.' } };
  try {
    let last = null;
    let statements = 0;
    for (const stmt of db.iterateStatements(sql)) {
      statements += 1;
      const cols = stmt.getColumnNames();
      const rows = [];
      let bytes = 0, truncated = false;
      while (stmt.step()) {
        if (truncated) continue;
        const row = stmt.get();
        bytes += JSON.stringify(row).length;
        if (rows.length >= maxRows || bytes > 1_000_000) truncated = true;
        else rows.push(row);
      }
      if (cols.length) last = { columns: cols.map((name) => ({ name, type_oid: null })), rows, truncated };
      stmt.free();
    }
    return { ok: true, result: last, statements, status: 'OK', rowcount: db.getRowsModified(), notices: [], duration_ms: ms() };
  } catch (e) {
    const message = String((e && e.message) || e);
    return { ok: false, notices: [], duration_ms: ms(), error: { sqlstate: sqlstate(message), message, detail: null, hint: null, position: null } };
  } finally {
    // Like the API (one connection per run): nothing the player leaves half-done survives the call.
    try { db.exec('ROLLBACK'); } catch { /* no transaction open */ }
  }
}

// The lab explorer: tables, columns, types, NOT NULL, primary key and row count.
async function schemaInfo({ schema }) {
  await engine;
  const db = dbs.get(schema);
  const rows = [];
  const tables = db.exec("SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name");
  for (const [t] of tables[0]?.values ?? []) {
    const n = db.exec(`SELECT count(*) FROM "${t}"`)[0].values[0][0];
    for (const [, col, type, nn, , pk] of db.exec(`PRAGMA table_info("${t}")`)[0]?.values ?? []) rows.push([t, col, type, !!nn, pk > 0, n]);
  }
  return { ok: true, result: { columns: [], rows, truncated: false } };
}

self.onmessage = async ({ data }) => {
  try {
    const out = data.kind === 'admin' ? await admin(data.script) : data.kind === 'schema' ? await schemaInfo(data) : await run(data);
    self.postMessage({ id: data.id, out });
  } catch (e) {
    self.postMessage({ id: data.id, out: { ok: false, error: { sqlstate: null, message: String((e && e.message) || e) } } });
  }
};
engine.then(() => self.postMessage({ ready: true, engine: 'SQLite' }), (e) => self.postMessage({ fatal: String((e && e.message) || e) }));
