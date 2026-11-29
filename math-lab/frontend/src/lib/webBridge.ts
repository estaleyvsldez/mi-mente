// Versión web (sin servidor): las peticiones /api/* se envían a un Web Worker
// que ejecuta la API de MATH LAB en Python dentro del navegador (Pyodide).

type Pending = { resolve: (v: { status: number; data: unknown }) => void };

export const IS_WEB = import.meta.env.VITE_WEB === "1";

let worker: Worker | null = null;
const pending = new Map<number, Pending>();
let seq = 0;

export function startWorker(onProgress: (msg: string) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    worker = new Worker(new URL("pyworker.js", document.baseURI).href);
    worker.onmessage = (ev: MessageEvent) => {
      const m = ev.data;
      if (m.type === "progress") onProgress(m.msg);
      else if (m.type === "ready") resolve();
      else if (m.type === "fatal") reject(new Error(m.msg));
      else if (typeof m.id === "number") {
        pending.get(m.id)?.resolve({ status: m.status, data: m.data });
        pending.delete(m.id);
      }
    };
    worker.onerror = (e) => reject(new Error(e.message || "No se pudo iniciar el motor"));
  });
}

export function bridgeRequest(method: string, url: string, body?: unknown): Promise<{ status: number; data: unknown }> {
  return new Promise((resolve) => {
    const id = ++seq;
    pending.set(id, { resolve });
    worker!.postMessage({ id, method, url, body });
  });
}
