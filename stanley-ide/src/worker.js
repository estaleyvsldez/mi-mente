// Worker del intérprete: CPython (Pyodide/WebAssembly) ejecutado localmente.
// Modo artefacto: los .zip/.whl se publican como JSON base64 y se sirven desde memoria.
function packFetch() {
  const orig = self.fetch.bind(self);
  self.fetch = async (u, o) => {
    const url = String(u instanceof Request ? u.url : u);
    const f = url.split("?")[0].split("/").pop();
    if (url.startsWith(BASE) && /\.(whl|zip)$/.test(f)) {
      const r = await orig(BASE + f + ".b64.json");
      if (r.ok) {
        const bin = atob(await r.json()), b = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) b[i] = bin.charCodeAt(i);
        return new Response(b, { status: 200, headers: { "Content-Type": "application/zip" } });
      }
      return new Response("", { status: 404 });
    }
    return orig(u, o);
  };
}

const BASE = new URL("../vendor/pyodide/", import.meta.url).href;
let py, rt, ctl, data, irq, LOCK = {};
const dec = new TextDecoder(), enc = new TextEncoder();
let outBuf = "", errBuf = "", lastFlush = 0, skipLeft = 0, outTotal = 0;

function flush() {
  if (outBuf) { postMessage({ t: "out", s: outBuf }); outBuf = ""; }
  if (errBuf) { postMessage({ t: "err", s: errBuf }); errBuf = ""; }
  lastFlush = Date.now();
}
function emit(kind, bytes) {
  let s = dec.decode(bytes, { stream: true });
  if (kind === "out") {
    outTotal += s.length;
    if (skipLeft > 0) { const k = Math.min(skipLeft, s.length); skipLeft -= k; s = s.slice(k); }
    outBuf += s;
  } else errBuf += s;
  if (outBuf.length + errBuf.length > 8192 || Date.now() - lastFlush > 60) flush();
  return bytes.length;
}

// Espera bloqueante (SharedArrayBuffer + Atomics) para input() y el depurador.
function block(msg) {
  flush();
  if (!ctl) throw new Error("Entrada interactiva no disponible: el navegador no está aislado (COOP/COEP).");
  Atomics.store(ctl, 0, 0);
  postMessage(msg);
  Atomics.wait(ctl, 0, 0);
  const st = Atomics.load(ctl, 0);
  if (st === 2) return undefined; // cancelado (undefined → None en Python)
  return dec.decode(data.slice(0, Atomics.load(ctl, 1)));
}

const readLine = (prompt) => block({ t: "input", prompt });
const pause = (state) => { const r = block({ t: "pause", state }); return r == null ? "stop" : r; };
// stdin sin SharedArrayBuffer (JSPI): Python se suspende y espera el mensaje "stdin" del campo de la consola.
let stdinWait = null, MODE = "replay";
const readLineAsync = (prompt) => { flush(); return new Promise((res) => { stdinWait = res; postMessage({ t: "input", prompt }); }); };
const pauseAsync = (state) => { flush(); return new Promise((res) => { stdinWait = (v) => res(v == null ? "stop" : v); postMessage({ t: "pause", state }); }); };

async function init(msg) {
  if (msg.sab) {
    ctl = new Int32Array(msg.sab, 0, 2);
    data = new Uint8Array(msg.sab, 8);
    irq = new Uint8Array(msg.irq);
  }
  if (msg.packed) packFetch();
  const { loadPyodide } = await import("../vendor/pyodide/pyodide.mjs");
  py = await loadPyodide({ indexURL: BASE, stdout: undefined, fullStdLib: false });
  py.setStdout({ write: (b) => emit("out", b) });
  py.setStderr({ write: (b) => emit("err", b) });
  py.setStdin({ stdin: () => { const s = readLine(""); if (s === null) throw new Error("cancel"); return s + "\n"; } });
  if (irq) py.setInterruptBuffer(irq);
  LOCK = (await (await fetch(BASE + "pyodide-lock.json")).json()).packages;
  await py.loadPackage([BASE + "packaging-26.1-py3-none-any.whl", BASE + "micropip-0.11.1-py3-none-any.whl"], { messageCallback: () => {} });
  const src = await (await fetch(new URL("./stanley.py", import.meta.url))).text();
  py.FS.writeFile("/home/pyodide/stanley.py", src);
  py.runPython("import sys; sys.path.insert(0, '/home/pyodide')");
  rt = py.pyimport("stanley");
  MODE = ctl ? "sab" : "replay";
  if (!ctl && typeof WebAssembly.Suspending === "function") {
    try { if ((await rt._jspi_test.callPromising(Promise.resolve(7))) === 7) MODE = "jspi"; } catch {}
  }
  rt.setup(readLine, pause, (s) => postMessage({ t: "post", d: JSON.parse(s) }), MODE, readLineAsync, pauseAsync);
  // reinstalar paquetes del usuario (desde caché offline si existe)
  for (const p of msg.packages || []) {
    try { await installPkg(p, true); } catch (e) { postMessage({ t: "err", s: `[PKG] No se pudo cargar ${p}: ${e.message}\n` }); }
  }
  postMessage({ t: "ready", version: py.runPython("import sys; sys.version.split()[0]"), pyodide: py.version, sab: !!ctl, mode: MODE });
}

async function installPkg(name, quiet) {
  const lock = LOCK;
  const key = name.toLowerCase();
  if (lock[key]) await py.loadPackage(key, { messageCallback: quiet ? () => {} : (m) => postMessage({ t: "sys", s: m + "\n" }) });
  else {
    const mp = py.pyimport("micropip");
    await mp.install(name);
  }
}

const ops = {
  async run(m) {
    if (irq) irq[0] = 0; // se limpia al inicio: un STOP durante la carga de paquetes sigue siendo válido
    const code = Object.entries(m.files).filter(([k]) => k.endsWith(".py")).map(([, v]) => v).join("\n");
    try { await py.loadPackagesFromImports(code, { messageCallback: (s) => postMessage({ t: "sys", s: s + "\n" }) }); } catch (e) { postMessage({ t: "sys", s: "[PKG] " + e.message + "\n" }); }
    skipLeft = m.skip || 0; outTotal = 0;
    const args = [JSON.stringify(m.files), m.entry, !!m.debug, JSON.stringify(m.bps || []), JSON.stringify(m.inputs || []), m.seed ?? undefined, !!m.record];
    const res = MODE === "jspi" ? await rt.run.callPromising(...args) : rt.run(...args);
    flush(); skipLeft = 0;
    return { res: JSON.parse(res), files: JSON.parse(rt.snapshot()), outTotal };
  },
  async repl(m) {
    if (irq) irq[0] = 0;
    if (/^\s*(import|from)\s/.test(m.src)) { try { await py.loadPackagesFromImports(m.src); } catch {} }
    const r = JSON.parse(MODE === "jspi" ? await rt.repl.callPromising(m.src) : rt.repl(m.src)); flush(); return r;
  },
  check: (m) => JSON.parse(rt.check(m.src)),
  outline: (m) => JSON.parse(rt.outline(m.src)),
  async complete(m) {
    if (!py._jediLoaded) { await py.loadPackage([BASE + "parso-0.8.6-py2.py3-none-any.whl", BASE + "jedi-0.19.2-py2.py3-none-any.whl"], { messageCallback: () => {} }); py._jediLoaded = true; }
    return JSON.parse(rt.complete(JSON.stringify(m.files), m.path, m.src, m.line, m.col));
  },
  async signature(m) { if (!py._jediLoaded) return null; return JSON.parse(rt.signature(m.src, m.line, m.col)); },
  exportZip: (m) => { const p = rt.export_zip(JSON.stringify(m.files), m.name); const b = p.toJs(); p.destroy(); return b; },
  importZip: (m) => JSON.parse(rt.import_zip(m.bytes)),
  async install(m) { await installPkg(m.name, false); return JSON.parse(rt.installed()); },
  installed: () => JSON.parse(rt.installed()),
  stdlib: () => JSON.parse(rt.stdlib_modules()),
  available: () => Object.values(LOCK).filter(p => p.package_type === "package" && !p.name.endsWith("-tests")).map(p => ({ name: p.name, version: p.version, depends: p.depends, imports: p.imports })),
  unsupported: () => rt.NOT_SUPPORTED.toJs({ dict_converter: Object.fromEntries }),
  async preImports(m) { try { await py.loadPackagesFromImports(m.src, { messageCallback: (s) => postMessage({ t: "sys", s: s + "\n" }) }); } catch (e) { postMessage({ t: "sys", s: "[PKG] " + e.message + "\n" }); } return true; },
};

onmessage = async (e) => {
  const m = e.data;
  if (m.op === "stdin") { const w = stdinWait; stdinWait = null; if (w) w(m.value); return; }
  if (m.op === "init") { try { await init(m); } catch (err) { postMessage({ t: "fatal", s: String(err && err.stack || err) }); } return; }
  try {
    const r = await ops[m.op](m);
    postMessage({ t: "res", id: m.id, r });
  } catch (err) {
    flush();
    postMessage({ t: "res", id: m.id, error: String(err && err.message || err) });
  }
};
