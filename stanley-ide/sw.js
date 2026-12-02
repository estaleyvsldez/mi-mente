// Service worker: modo offline + aislamiento de origen (COOP/COEP) para SharedArrayBuffer.
const V = "stanley-v2";
const PKG = "stanley-pkgs";
const CDN = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const VENDOR = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json",
  "micropip-0.11.1-py3-none-any.whl", "packaging-26.1-py3-none-any.whl", "jedi-0.19.2-py2.py3-none-any.whl", "parso-0.8.6-py2.py3-none-any.whl",
  "numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl", "pandas-3.0.2-cp314-cp314-pyemscripten_2026_0_wasm32.whl",
  "python_dateutil-2.9.0.post0-py2.py3-none-any.whl", "pytz-2026.1.post1-py2.py3-none-any.whl", "six-1.17.0-py2.py3-none-any.whl"];
const CORE = ["./", "index.html", "styles.css", "dist/app.js", "src/worker.js", "src/stanley.py", "manifest.webmanifest",
  "icons/icon-192.png", "icons/icon-512.png", "icons/icon-180.png", ...VENDOR.map((f) => "vendor/pyodide/" + f)];

self.addEventListener("install", (e) => { e.waitUntil(caches.open(V).then((c) => c.addAll(CORE)).then(() => self.skipWaiting())); });
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== V && k !== PKG).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

function coi(r) {
  if (!r || r.status === 0) return r;
  const h = new Headers(r.headers);
  h.set("Cross-Origin-Opener-Policy", "same-origin");
  h.set("Cross-Origin-Embedder-Policy", "require-corp");
  h.set("Cross-Origin-Resource-Policy", "cross-origin");
  return new Response(r.body, { status: r.status, statusText: r.statusText, headers: h });
}
async function cacheFirst(cacheName, req, url) {
  const c = await caches.open(cacheName);
  const hit = await c.match(req, { ignoreSearch: true }) || (url && await c.match(url));
  if (hit) return hit;
  const r = await fetch(url || req, url ? { mode: "cors" } : undefined);
  if (r.ok) c.put(req, r.clone());
  return r;
}
async function shell(req) {
  const c = await caches.open(V);
  const hit = await c.match(req, { ignoreSearch: true });
  const net = fetch(req).then((r) => { if (r.ok) c.put(req, r.clone()); return r; }).catch(() => null);
  return hit || (await net) || (req.mode === "navigate" ? c.match("index.html") : Response.error());
}
self.addEventListener("fetch", (e) => {
  const req = e.request; if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin === location.origin) {
    const scope = new URL(self.registration.scope);
    const rel = url.pathname.slice(scope.pathname.length);
    if (rel.startsWith("vendor/pyodide/")) {
      const f = rel.slice("vendor/pyodide/".length);
      if (VENDOR.includes(f)) return e.respondWith(cacheFirst(V, req).then(coi));
      return e.respondWith(cacheFirst(PKG, req, CDN + f).then(coi)); // paquetes de Pyodide bajo demanda
    }
    return e.respondWith(shell(req).then(coi));
  }
  if (url.host === "cdn.jsdelivr.net" || url.host === "files.pythonhosted.org") return e.respondWith(cacheFirst(PKG, req));
  if (url.host === "pypi.org") {
    return e.respondWith(caches.open(PKG).then((c) => fetch(req).then((r) => { if (r.ok) c.put(req, r.clone()); return r; }).catch(() => c.match(req))));
  }
});
