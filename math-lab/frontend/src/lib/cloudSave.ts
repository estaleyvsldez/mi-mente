// Guardado del progreso en claude.ai (versión web publicada como Artifact).
//
// El progreso es una base de datos SQLite que vive en el navegador. Aquí se
// comprime (gzip), se pasa a base64 y se guarda en el espacio PRIVADO del
// estudiante (`data/users/<id>/…`) de la capacidad `db`, en trozos de
// < 256 KiB. Cada guardado usa una «generación» nueva: primero se escriben los
// trozos, después el índice que los señala, y al final se borran los viejos;
// así nunca queda un guardado a medias.

type DocRef = {
  get(): Promise<{ exists: boolean; data(): Record<string, unknown> | undefined }>;
  set(d: Record<string, unknown>): Promise<void>;
  delete(): Promise<void>;
};
type Db = { doc(path: string): DocRef };
type User = { id(): Promise<string | null> };
type ClaudeGlobal = { use(name: string): Promise<unknown> };

const CHUNK = 180_000; // caracteres base64 por documento

export interface CloudStore {
  load(): Promise<Uint8Array | null>;
  save(bytes: Uint8Array): Promise<void>;
}

async function pipe(bytes: Uint8Array, stream: CompressionStream | DecompressionStream): Promise<Uint8Array> {
  const out = new Response(new Blob([bytes as BlobPart]).stream().pipeThrough(stream));
  return new Uint8Array(await out.arrayBuffer());
}

function toB64(bytes: Uint8Array): string {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

function fromB64(s: string): Uint8Array {
  const bin = atob(s);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function withTimeout<T>(p: Promise<T>, ms: number): Promise<T | null> {
  return Promise.race([p, new Promise<null>((r) => setTimeout(() => r(null), ms))]);
}

/** Devuelve el almacén en la nube, o null si esta vista no lo ofrece (fuera de claude.ai, sin sesión…). */
export async function openCloud(): Promise<CloudStore | null> {
  const claude = (window as unknown as { claude?: ClaudeGlobal }).claude;
  if (!claude?.use) return null;
  const got = await withTimeout(Promise.all([claude.use("db"), claude.use("user")]), 10_000);
  if (!got) return null;
  const [db, user] = got as [Db | null, User | null];
  const uid = await user?.id().catch(() => null);
  if (!db || !uid) return null;
  const base = `data/users/${uid}`;
  const manifest = db.doc(`${base}/mathlab`);

  return {
    async load() {
      const snap = await manifest.get();
      const m = snap.exists ? (snap.data() as { gen?: string; n?: number } | undefined) : undefined;
      if (!m?.gen || !m.n) return null;
      const parts = await Promise.all(
        Array.from({ length: m.n }, (_, i) => db.doc(`${base}/mathlab_${m.gen}_${i}`).get()),
      );
      if (parts.some((p) => !p.exists)) return null;
      const b64 = parts.map((p) => String((p.data() as { d?: string }).d ?? "")).join("");
      return pipe(fromB64(b64), new DecompressionStream("gzip"));
    },
    async save(bytes) {
      const prev = await manifest.get();
      const old = prev.exists ? (prev.data() as { gen?: string; n?: number } | undefined) : undefined;
      const b64 = toB64(await pipe(bytes, new CompressionStream("gzip")));
      const gen = Date.now().toString(36);
      const n = Math.max(1, Math.ceil(b64.length / CHUNK));
      for (let i = 0; i < n; i++) {
        await db.doc(`${base}/mathlab_${gen}_${i}`).set({ d: b64.slice(i * CHUNK, (i + 1) * CHUNK) });
      }
      await manifest.set({ gen, n, bytes: bytes.length, savedAt: new Date().toISOString() });
      if (old?.gen && old.n && old.gen !== gen) {
        for (let i = 0; i < old.n; i++) await db.doc(`${base}/mathlab_${old.gen}_${i}`).delete().catch(() => undefined);
      }
    },
  };
}
