// Web Worker de la versión web: arranca Python (Pyodide) con el motor y la API
// de MATH LAB, atiende las peticiones /api/* del frontend y guarda el progreso
// (la base de datos SQLite) en el almacenamiento del navegador (IndexedDB).
/* global loadPyodide */
importScripts("pyodide/pyodide.js");

// Los paquetes se publican con extensión .wasm porque algunos visores no sirven .whl/.zip;
// los bytes son los del archivo original.
const WHEELS = __WHEELS__;
const DB_PATH = "/data/mathlab.db";

function idb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open("mathlab", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("kv");
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}
async function idbGet(key) {
  try {
    const db = await idb();
    return await new Promise((res) => {
      const r = db.transaction("kv").objectStore("kv").get(key);
      r.onsuccess = () => res(r.result || null);
      r.onerror = () => res(null);
    });
  } catch {
    return null;
  }
}
async function idbSet(key, value) {
  try {
    const db = await idb();
    await new Promise((res) => {
      const tx = db.transaction("kv", "readwrite");
      tx.objectStore("kv").put(value, key);
      tx.oncomplete = res;
      tx.onerror = res;
    });
  } catch {
    /* sin almacenamiento: la sesión funciona, pero el progreso no se guarda */
  }
}

let py = null;
let handle = null;
// El hilo principal envía primero {type:"init", restore, cloud}: el guardado
// restaurado (de claude.ai o null) y si se usa la nube para guardar.
let initResolve;
const initMsg = new Promise((r) => (initResolve = r));
let useCloud = false;
const progress = (msg) => postMessage({ type: "progress", msg });

const ready = (async () => {
  const base = new URL("pyodide/", self.location.href).href;
  progress("Cargando Python…");
  py = await loadPyodide({ indexURL: base, stdLibURL: base + "python_stdlib.wasm" });
  progress("Instalando el motor matemático…");
  for (const w of WHEELS) {
    const buf = await (await fetch(base + "pkgs/" + w)).arrayBuffer();
    py.unpackArchive(buf, "wheel");
  }
  const app = await (await fetch(base + "mathlab.wasm")).arrayBuffer();
  py.unpackArchive(app, "zip", { extractDir: "/app" });
  py.FS.mkdirTree("/data");
  const init = await initMsg;
  useCloud = !!init.cloud;
  const saved = init.restore || (useCloud ? null : await idbGet("db"));
  if (saved) py.FS.writeFile(DB_PATH, new Uint8Array(saved));
  progress("Preparando el currículo (280 temas)…");
  const bridge = await (await fetch(base + "bridge.py.txt")).text();
  py.runPython(bridge);
  handle = py.globals.get("handle");
  postMessage({ type: "ready" });
})().catch((e) => postMessage({ type: "fatal", msg: String((e && e.message) || e) }));

let saving = Promise.resolve();
onmessage = async (ev) => {
  if (ev.data && ev.data.type === "init") return initResolve(ev.data);
  const { id, method, url, body } = ev.data;
  await ready;
  if (!handle) return postMessage({ id, status: 503, data: { detail: "El motor no pudo arrancar." } });
  const out = JSON.parse(handle(method, url, body === undefined ? "" : JSON.stringify(body)));
  postMessage({ id, status: out.status, data: out.data });
  if (method !== "GET") {
    const bytes = py.FS.readFile(DB_PATH);
    if (useCloud) postMessage({ type: "db", bytes });
    saving = saving.then(() => idbSet("db", bytes)); // copia local de respaldo
  }
};
