/* NeuroMemory: copia en la nube del progreso (capacidad db del artifact). */
(function () {
  'use strict';
  var CHUNK = 180000; // caracteres base64 por documento (límite 256 KiB)
  var state = { db: null, uid: null, ready: false, readOk: false, inflight: false, pending: null, lastGen: null, lastN: 0 };

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  function withTimeout(p, ms) {
    return Promise.race([p, sleep(ms).then(function () { throw new Error('timeout'); })]);
  }

  async function getClaude() {
    for (var i = 0; i < 40; i++) {
      try { if (globalThis.claude && typeof globalThis.claude.use === 'function') return globalThis.claude; } catch (e) {}
      await sleep(100);
    }
    return null;
  }

  var connecting = null;
  function connect() {
    if (connecting) return connecting;
    connecting = (async function () {
      var c = await getClaude();
      if (!c) return false;
      var db = await c.use('db');
      var user = await c.use('user');
      if (!db || !user) return false;
      var uid = await user.id();
      if (!uid) return false;
      state.db = db; state.uid = String(uid); state.ready = true;
      return true;
    })().catch(function (e) { console.warn('NeuroMemory nube: sin conexión', e); return false; });
    return connecting;
  }

  function col() { return state.db.collection('data/users/' + state.uid); }

  function b64encode(u8) {
    var s = '', step = 0x8000;
    for (var i = 0; i < u8.length; i += step) s += String.fromCharCode.apply(null, u8.subarray(i, i + step));
    return btoa(s);
  }
  function b64decode(str) {
    var bin = atob(str), u8 = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
    return u8;
  }
  async function pipe(u8, Stream, mode) {
    var cs = new Stream(mode);
    var buf = await new Response(new Blob([u8]).stream().pipeThrough(cs)).arrayBuffer();
    return new Uint8Array(buf);
  }
  var canGz = typeof CompressionStream === 'function' && typeof DecompressionStream === 'function';

  async function getRetry(ref) {
    try { return await ref.get(); }
    catch (e) {
      if (e && e.code === 'unavailable') { await sleep(400 + Math.random() * 600); return ref.get(); }
      throw e;
    }
  }
  async function setRetry(ref, data) {
    try { return await ref.set(data); }
    catch (e) {
      if (e && e.code === 'unavailable') { await sleep(400 + Math.random() * 600); return ref.set(data); }
      throw e;
    }
  }

  /* Devuelve {bytes, ts} | {bytes:null, ts:0} si no hay copia | null si no se pudo leer. */
  async function load() {
    var ok = await connect();
    if (!ok) return null;
    var meta = await getRetry(col().doc('nm_meta'));
    if (!meta.exists) { state.readOk = true; return { bytes: null, ts: 0 }; }
    var m = meta.data();
    var parts = [];
    for (var i = 0; i < m.n; i++) {
      var sn = await getRetry(col().doc('nm_' + m.gen + '_c' + i));
      if (!sn.exists) throw new Error('fragmento ausente');
      parts.push(sn.data().d);
    }
    var raw = b64decode(parts.join(''));
    var bytes = m.gz ? await pipe(raw, DecompressionStream, 'gzip') : raw;
    state.lastGen = m.gen; state.lastN = m.n; state.readOk = true;
    return { bytes: bytes, ts: Number(m.ts) || 0 };
  }

  async function doSave(bytes, ts) {
    var gz = canGz;
    var payload = gz ? await pipe(bytes, CompressionStream, 'gzip') : bytes;
    var str = b64encode(payload);
    var gen = String(ts) + Math.random().toString(36).slice(2, 6);
    var n = Math.max(1, Math.ceil(str.length / CHUNK));
    for (var i = 0; i < n; i++) await setRetry(col().doc('nm_' + gen + '_c' + i), { d: str.slice(i * CHUNK, (i + 1) * CHUNK) });
    await setRetry(col().doc('nm_meta'), { gen: gen, n: n, ts: ts, gz: gz, v: 1 });
    var oldGen = state.lastGen, oldN = state.lastN;
    state.lastGen = gen; state.lastN = n;
    if (oldGen && oldGen !== gen) {
      for (var j = 0; j < oldN; j++) { try { await col().doc('nm_' + oldGen + '_c' + j).delete(); } catch (e) {} }
    }
  }

  async function pump() {
    if (state.inflight) return;
    state.inflight = true;
    try {
      while (state.pending) {
        var job = state.pending; state.pending = null;
        try { await doSave(job.bytes, job.ts); }
        catch (e) {
          console.warn('NeuroMemory nube: no se pudo guardar', e);
          if (e && (e.code === 'revoked' || e.code === 'not_granted' || e.code === 'invalid_argument' || e.code === 'quota_exceeded')) { state.ready = false; break; }
        }
      }
    } finally { state.inflight = false; }
  }

  /* Solo guarda en la nube después de haber leído la copia existente: así nunca se pisa un progreso guardado. */
  function save(bytes, ts) {
    if (!state.ready || !state.readOk) return;
    state.pending = { bytes: bytes, ts: ts };
    pump();
  }

  globalThis.__nmCloud = {
    load: function (ms) { return withTimeout(load(), ms || 12000).catch(function (e) { console.warn('NeuroMemory nube: no se pudo leer', e); return null; }); },
    loadLate: function () { return load().catch(function () { return null; }); },
    save: save,
    isReadOk: function () { return state.readOk; }
  };
})();
