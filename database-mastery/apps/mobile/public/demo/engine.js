// DATABASE MASTERY demo engine: real PostgreSQL (PGlite = Postgres compiled to WebAssembly) in the browser.
// Used inside a Web Worker (pg-worker.js) so the page can stop a runaway statement; falls back to the main thread.
// Pinned PGlite from the jsDelivr CDN (CORS-enabled): the page ships no third-party binaries of its own.
import { PGlite } from 'https://cdn.jsdelivr.net/npm/@electric-sql/pglite@0.6.3/dist/index.js';

export function createEngine() {
  const asText = (v) => v; // keep dates and timestamps exactly as PostgreSQL prints them
  const db = PGlite.create({ parsers: { 1082: asText, 1083: asText, 1114: asText, 1184: asText, 1186: asText } });

  const run = async ({ schema, sql, maxRows }) => {
    const pg = await db;
    const notices = [];
    const t0 = performance.now();
    await pg.exec(`SET search_path TO "${schema}"`);
    try {
      const res = await pg.exec(sql, { rowMode: 'array', onNotice: (n) => notices.push(`${n.severity}: ${n.message}`) });
      let last = null, affected = 0;
      for (const r of res) {
        if (r.fields && r.fields.length) last = r;
        affected = r.affectedRows ?? affected;
      }
      let result = null;
      if (last) {
        let bytes = 0, rows = [], truncated = false;
        for (const row of last.rows) {
          const clean = row.map((v) => (typeof v === 'bigint' ? v.toString() : v instanceof Date ? v.toISOString() : v && typeof v === 'object' && !(Array.isArray(v)) ? JSON.stringify(v) : v));
          bytes += JSON.stringify(clean).length;
          if (rows.length >= maxRows || bytes > 1_000_000) { truncated = true; break; }
          rows.push(clean);
        }
        result = { columns: last.fields.map((f) => ({ name: f.name, type_oid: f.dataTypeID })), rows, truncated };
      }
      return { ok: true, result, statements: res.length, status: 'OK', rowcount: affected, notices: notices.slice(0, 10), duration_ms: Math.round((performance.now() - t0) * 10) / 10 };
    } catch (e) {
      return {
        ok: false, notices: notices.slice(0, 10), duration_ms: Math.round((performance.now() - t0) * 10) / 10,
        error: { sqlstate: e.code ?? null, message: e.message ?? String(e), detail: e.detail ?? null, hint: e.hint ?? null, position: e.position ? Number(e.position) : null },
      };
    } finally {
      // Like the API (one connection per run): nothing the player leaves half-done survives the call.
      if (pg.isInTransaction && pg.isInTransaction()) await pg.exec('ROLLBACK').catch(() => {});
    }
  };

  const admin = async ({ script }) => { const pg = await db; await pg.exec(script); return { ok: true }; };

  return { run, admin, ready: db.then(() => true) };
}
