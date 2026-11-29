// Versión web (sin servidor): las peticiones /api/* se envían a un Web Worker
// que ejecuta la API de MATH LAB en Python dentro del navegador (Pyodide).
// El progreso se guarda en claude.ai (capacidad `db`) cuando está disponible.
import { openCloud, type CloudStore } from "./cloudSave";

type Pending = { resolve: (v: { status: number; data: unknown }) => void };
export type SaveState = "local" | "saving" | "saved" | "error";

export const IS_WEB = import.meta.env.VITE_WEB === "1";

let worker: Worker | null = null;
const pending = new Map<number, Pending>();
let seq = 0;
let cloud: CloudStore | null = null;
let saveTimer: ReturnType<typeof setTimeout> | null = null;
let lastBytes: Uint8Array | null = null;
let saveChain: Promise<void> = Promise.resolve();
const listeners = new Set<(s: SaveState) => void>();
let saveState: SaveState = "local";

function setSaveState(s: SaveState) {
  saveState = s;
  listeners.forEach((fn) => fn(s));
}
export function onSaveState(fn: (s: SaveState) => void): () => void {
  listeners.add(fn);
  fn(saveState);
  return () => listeners.delete(fn);
}

function flush() {
  if (!cloud || !lastBytes) return;
  const bytes = lastBytes;
  lastBytes = null;
  setSaveState("saving");
  saveChain = saveChain
    .then(() => cloud!.save(bytes))
    .then(() => setSaveState(lastBytes ? "saving" : "saved"))
    .catch(() => setSaveState("error"));
}

function scheduleSave(bytes: Uint8Array) {
  lastBytes = bytes;
  setSaveState("saving");
  if (saveTimer) clearTimeout(saveTimer);
  saveTimer = setTimeout(flush, 2500); // agrupa varios cambios seguidos en un solo guardado
}

if (typeof document !== "undefined") {
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden" && lastBytes) {
      if (saveTimer) clearTimeout(saveTimer);
      flush();
    }
  });
}

export async function startWorker(onProgress: (msg: string) => void): Promise<void> {
  onProgress("Recuperando tu progreso…");
  cloud = await openCloud().catch(() => null);
  let restore: Uint8Array | null = null;
  if (cloud) {
    try {
      restore = await cloud.load();
      setSaveState("saved");
    } catch {
      setSaveState("error");
    }
  }
  return new Promise((resolve, reject) => {
    worker = new Worker(new URL("pyworker.js", document.baseURI).href);
    worker.onmessage = (ev: MessageEvent) => {
      const m = ev.data;
      if (m.type === "progress") onProgress(m.msg);
      else if (m.type === "ready") resolve();
      else if (m.type === "fatal") reject(new Error(m.msg));
      else if (m.type === "db") scheduleSave(m.bytes as Uint8Array);
      else if (typeof m.id === "number") {
        pending.get(m.id)?.resolve({ status: m.status, data: m.data });
        pending.delete(m.id);
      }
    };
    worker.onerror = (e) => reject(new Error(e.message || "No se pudo iniciar el motor"));
    worker.postMessage({ type: "init", restore, cloud: !!cloud });
  });
}

export function bridgeRequest(method: string, url: string, body?: unknown): Promise<{ status: number; data: unknown }> {
  return new Promise((resolve) => {
    const id = ++seq;
    pending.set(id, { resolve });
    worker!.postMessage({ id, method, url, body });
  });
}
