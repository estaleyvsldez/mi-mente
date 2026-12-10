/**
 * Demo build engine (EXPO_PUBLIC_DEMO=1): the same API surface as services/api, but running in the browser so the game can
 * be shown as a single web page with no server. SQL runs on real PostgreSQL (PGlite: Postgres compiled to WebAssembly) in
 * a Web Worker; content, datasets and rules are exported from the server code (services/api/scripts/export_demo.py).
 *
 * Honest limits (documented in docs/PROGRESS.md): grading happens on the device, so a technical player could cheat; progress
 * lives only in this browser; there are no accounts. The real app uses the API, where grading is server-side.
 */
import type * as A from '../types';
import { ApiError } from '../errors';
import C from './content.json';

export const DEMO = process.env.EXPO_PUBLIC_DEMO === '1';

type Json = Record<string, any>;
type Exec = A.ExecResult;
const content = C as unknown as Json;
const THRESHOLD: number = content.threshold;
const COMP: Record<string, string> = content.competencies;
const TERR: Json[] = content.territories;
const NODES: Record<string, Json> = Object.fromEntries(TERR.flatMap((t) => t.nodes.map((n: Json) => [n.id, n])));
const KEYS: Record<string, Json> = Object.fromEntries(content.lesson_keys.map((k: Json) => [`${k.lesson}:${k.step}`, k]));
const SEEDS: number[] = [content.visible_seed, ...content.hidden_seeds];

// ------------------------------------------------------------------------------------------ PostgreSQL worker ---
const WATCHDOG_MS = 6000;
type Pending = {
  resolve: (v: any) => void;
  timer: ReturnType<typeof setTimeout> | null;
};
let worker: Worker | null = null;
let ready: Promise<void> | null = null;
let seq = 0;
const pending = new Map<number, Pending>();
const labs = new Map<string, { schema: string; dataset: string; seed: number }>();
const base = () => ((globalThis as any).DM_DEMO_BASE as string | undefined) ?? './';

type Engine = {
  run: (m: Json) => Promise<any>;
  admin: (m: Json) => Promise<any>;
  ready: Promise<boolean>;
};
let inline: Engine | null = null; // main-thread fallback when the viewer does not allow module workers (no watchdog)

async function inlineEngine(): Promise<Engine> {
  for (let i = 0; i < 300 && !(globalThis as any).DM_ENGINE_MOD; i++) await new Promise((r) => setTimeout(r, 100));
  const mod = (globalThis as any).DM_ENGINE_MOD;
  if (!mod) throw new ApiError(500, 'PostgreSQL no pudo arrancar en este navegador.');
  const e: Engine = mod.createEngine();
  await e.ready;
  return e;
}

// Which engine runs the labs. PostgreSQL (PGlite) first; if the page's host forbids downloading its WebAssembly files,
// real SQLite (sql.js) instead. Once SQLite was needed, a watchdog restart goes straight back to it.
let engineKind: 'PostgreSQL' | 'SQLite' = 'PostgreSQL';
export const engineName = () => engineKind;

function startWorker(url: string, opts?: WorkerOptions): Promise<Worker> {
  return new Promise((res, rej) => {
    let w: Worker;
    try {
      w = new Worker(url, opts);
    } catch (e) {
      return rej(e);
    }
    w.onmessage = ({ data }) => {
      if (data.ready) {
        w.onmessage = ({ data }) => {
          const p = pending.get(data.id);
          if (!p) return;
          if (p.timer) clearTimeout(p.timer);
          pending.delete(data.id);
          p.resolve(data.out);
        };
        return res(w);
      }
      if (data.fatal) {
        w.terminate();
        rej(new Error(data.fatal));
      }
    };
    w.onerror = (e) => {
      e.preventDefault?.();
      w.terminate();
      rej(new Error('worker'));
    };
  });
}

function boot(): Promise<void> {
  if (ready) return ready;
  const sqlite = () => startWorker(`${base()}demo/sqlite-worker.js`).then((w) => ((engineKind = 'SQLite'), w));
  const first = engineKind === 'SQLite' ? sqlite() : startWorker(`${base()}demo/pg-worker.js`, { type: 'module' }).catch(sqlite);
  ready = first
    .then(
      (w) => void (worker = w),
      () => inlineEngine().then((e) => void ((inline = e), (engineKind = 'PostgreSQL'))),
    )
    .then(async () => {
      for (const l of labs.values()) await admin(seedScript(l.schema, l.dataset, l.seed)); // after a watchdog restart
    });
  ready.catch(() => (ready = null));
  return ready;
}

/** Start downloading and booting PostgreSQL early (called from the splash screen in the demo build). */
export function warmUp() {
  if (DEMO) boot().catch(() => {});
}

function post(msg: Json, watchdog: boolean): Promise<any> {
  const id = ++seq;
  if (inline) return msg.kind === 'admin' ? inline.admin(msg) : inline.run(msg);
  return new Promise((resolve) => {
    const timer = watchdog
      ? setTimeout(() => {
          // The browser cannot cancel inside PGlite: stop the whole engine and start a clean one (labs are re-seeded).
          worker?.terminate();
          worker = null;
          ready = null;
          for (const [k, p] of pending) {
            if (p.timer) clearTimeout(p.timer);
            pending.delete(k);
            p.resolve(TIMEOUT);
          }
        }, WATCHDOG_MS)
      : null;
    pending.set(id, { resolve, timer });
    worker!.postMessage({ id, ...msg });
  });
}
const TIMEOUT: Exec = {
  ok: false,
  duration_ms: WATCHDOG_MS,
  error: {
    sqlstate: '57014',
    message: 'canceling statement due to statement timeout',
    hint: 'El laboratorio se ha reiniciado con sus datos originales.',
  },
};

async function admin(script: string) {
  if (!worker && !inline) await boot();
  const r = await post({ kind: 'admin', script }, false);
  if (!r.ok) throw new ApiError(500, r.error?.message ?? 'admin');
}
async function run(schema: string, sql: string, maxRows = 500): Promise<Exec> {
  await boot();
  return post({ kind: 'run', schema, sql, maxRows }, true);
}
const seedScript = (schema: string, dataset: string, seed: number) =>
  `DROP SCHEMA IF EXISTS "${schema}" CASCADE; CREATE SCHEMA "${schema}"; SET search_path TO "${schema}";\n${content.datasets[dataset][String(seed)]}`;

let labSeq = 0;
async function provision(dataset: string, seed = content.visible_seed as number, prefix = 'lab') {
  const schema = `${prefix}_${Date.now().toString(36)}_${++labSeq}`;
  await boot();
  await admin(seedScript(schema, dataset, seed));
  return schema;
}
const drop = (schema: string) => admin(`DROP SCHEMA IF EXISTS "${schema}" CASCADE`).catch(() => {});

// ----------------------------------------------------------------------------------------------- local state ---
type State = {
  user: {
    id: string;
    display_name: string;
    is_guest: boolean;
    onboarded: boolean;
    email?: string;
  } | null;
  xp: number;
  mastery: Record<string, { p_known: number; evidence: number; unassisted: number }>;
  done: Record<
    string,
    {
      completed_at: string | null;
      best_grade?: string;
      best_score?: number;
      plays: number;
    }
  >;
  achievements: Record<string, string>;
  answers: Record<string, { tries: number; correct: boolean }>;
  attempts: Record<string, Json>;
  lastVariant: Json | null;
};
const KEY = 'dm.demo.v1';
const fresh = (): State => ({
  user: null,
  xp: 0,
  mastery: {},
  done: {},
  achievements: {},
  answers: {},
  attempts: {},
  lastVariant: null,
});
function load(): State {
  try {
    return {
      ...fresh(),
      ...JSON.parse(globalThis.localStorage?.getItem(KEY) ?? '{}'),
    };
  } catch {
    return fresh();
  }
}
let S: State = load();
const save = () => {
  try {
    globalThis.localStorage?.setItem(KEY, JSON.stringify(S));
  } catch {
    /* private mode: progress lasts for this visit */
  }
};
const need = () => {
  if (!S.user) throw new ApiError(401, 'not_authenticated');
  return S.user;
};
const tokens = () => ({ access_token: 'demo', refresh_token: 'demo' });
const uid = () => Math.random().toString(36).slice(2) + Date.now().toString(36);

// ---------------------------------------------------------------------------------- progress (port of progress.py) ---
const [P_INIT, P_TRANSIT, P_SLIP, P_GUESS] = [0.1, 0.2, 0.1, 0.15];
function bkt(p: number, correct: boolean, w: number) {
  let post = correct ? (p * (1 - P_SLIP)) / (p * (1 - P_SLIP) + (1 - p) * P_GUESS) : (p * P_SLIP) / (p * P_SLIP + (1 - p) * (1 - P_GUESS));
  post = post + (1 - post) * P_TRANSIT;
  return Math.min(0.99, Math.max(0.01, p + w * (post - p)));
}
function evidence(comps: string[], correct: boolean, w: number) {
  if (w <= 0) return;
  for (const c of comps) {
    const m = S.mastery[c] ?? { p_known: P_INIT, evidence: 0, unassisted: 0 };
    S.mastery[c] = {
      p_known: bkt(m.p_known, correct, w),
      evidence: m.evidence + 1,
      unassisted: m.unassisted + (correct && w >= 1 ? 1 : 0),
    };
  }
}
const unlock = (code: string) => (S.achievements[code] ? false : ((S.achievements[code] = new Date().toISOString()), true));
/** Texts that name the engine the player is using right now say SQLite when the demo had to fall back to it. */
const byEngine = <T>(o: T): T =>
  engineKind === 'PostgreSQL' ? o : JSON.parse(JSON.stringify(o).replace(/\b(de|en) PostgreSQL\b/g, `$1 ${engineKind}`));
const achRef = (code: string) => ({
  code,
  title: content.achievements[code][0],
  description: byEngine(content.achievements[code][1] as string),
});
function levelFor(xp: number): [number, number, number] {
  const need = (n: number) => Math.floor(60 * Math.pow(n - 1, 1.6));
  let l = 1;
  while (need(l + 1) <= xp) l++;
  return [l, need(l), need(l + 1)];
}
function nodeState(n: Json) {
  const miss = n.requires_nodes.filter((x: string) => !S.done[x]?.completed_at);
  const missM = n.requires_mastery.filter(
    (m: string) => !(S.mastery[m] && S.mastery[m].p_known >= THRESHOLD && S.mastery[m].unassisted >= 1),
  );
  const reqs = [
    ...miss.map((x: string) => `Completar «${NODES[x].title}»`),
    ...missM.map((m: string) => `Dominio ≥ 90 % en ${COMP[m]} (ahora ${Math.round(100 * (S.mastery[m]?.p_known ?? 0.1))} %)`),
  ];
  const d = S.done[n.id];
  let state: A.NodeState;
  if (d?.completed_at)
    state =
      n.competencies.length && n.competencies.every((x: string) => (S.mastery[x]?.p_known ?? 0) >= THRESHOLD) ? 'mastered' : 'completed';
  else if (reqs.length) state = 'locked';
  else if (!n.implemented) state = 'building';
  else state = 'available';
  return {
    state,
    requirements: reqs,
    best_grade: d?.best_grade ?? null,
    plays: d?.plays ?? 0,
  };
}
function nextStep(): A.Profile['next'] {
  for (const t of TERR)
    for (const n of t.nodes)
      if (nodeState(n).state === 'available')
        return {
          node_id: n.id,
          kind: n.kind,
          title: n.title,
          company: n.company ?? null,
          why: 'Siguiente paso de tu ruta en SQL City.',
        };
  const weakest = ['SQL.SELECT', 'SQL.WHERE', 'SQL.ORDER'].reduce((a, b) =>
    (S.mastery[b]?.p_known ?? 0) < (S.mastery[a]?.p_known ?? 0) ? b : a,
  );
  const p = S.mastery[weakest]?.p_known ?? 0;
  if (p < THRESHOLD)
    return {
      node_id: 'sql-m1',
      kind: 'mission',
      title: 'Clientes VIP (nueva variante)',
      company: 'Global Retail',
      why: `Para desbloquear lo siguiente necesitas 90 % en ${COMP[weakest]} (tienes ${Math.round(p * 100)} %). Cada repetición trae otro encargo.`,
    };
  return {
    node_id: null,
    kind: 'building',
    title: 'Filtros profesionales',
    company: null,
    why: 'Has dominado lo disponible. Las siguientes lecciones de SQL City llegan en la etapa 2.',
  };
}
function profile(): A.Profile {
  const u = need();
  const [level, lo, hi] = levelFor(S.xp);
  const atts = Object.values(S.attempts);
  const city = TERR.find((t) => t.id === 'sql-city')!.nodes;
  return {
    user: {
      id: u.id,
      display_name: u.display_name,
      is_guest: u.is_guest,
      onboarded: u.onboarded,
    },
    rank: {
      index: 0,
      title: content.ranks[0][0],
      next: content.ranks[1][0],
      next_requirement: content.ranks[1][1],
    },
    ranks: content.ranks.map((r: string[]) => ({
      title: r[0],
      requirement: r[1],
    })),
    xp: S.xp,
    level,
    level_floor: lo,
    level_ceil: hi,
    competencies: Object.entries(COMP).map(([id, name]) => ({
      id,
      name,
      p: Math.round((S.mastery[id]?.p_known ?? 0) * 1000) / 1000,
      evidence: S.mastery[id]?.evidence ?? 0,
      unassisted: S.mastery[id]?.unassisted ?? 0,
    })),
    mastery_threshold: THRESHOLD,
    achievements: Object.entries(content.achievements as Record<string, string[]>).map(([code, [title, description]]) => ({
      code,
      title,
      description: byEngine(description),
      unlocked_at: S.achievements[code] ?? null,
    })),
    stats: {
      lessons_completed: Object.keys(content.lessons).filter((l) => S.done[l]?.completed_at).length,
      missions_passed: atts.filter((a) => a.passed).length,
      queries: atts.reduce((s, a) => s + a.runs, 0),
      errors: atts.reduce((s, a) => s + a.errors, 0),
      hints: atts.reduce((s, a) => s + a.hints_used, 0),
    },
    territory_progress: {
      'sql-city': [city.filter((n: Json) => S.done[n.id]?.completed_at).length, city.length],
    },
    next: nextStep(),
  };
}

// ------------------------------------------------------------------------------------ grading (port of grading.py) ---
const norm = (v: unknown) => {
  if (v === null || v === undefined) return '∅';
  if (typeof v === 'boolean') return v ? 'True' : 'False';
  if (typeof v === 'number' || (typeof v === 'string' && /^-?\d+(\.\d+)?$/.test(v))) return (Math.round(Number(v) * 100) / 100).toFixed(2);
  return String(v);
};
function compare(user: A.ResultSet | null | undefined, ref: A.ResultSet | null | undefined, orderCol: number | null): Json | null {
  if (!user && ref) return { kind: 'no_result' };
  const uc = (user?.columns ?? []).map((c) => c.name);
  const rc = (ref?.columns ?? []).map((c) => c.name);
  if (user && ref && uc.length !== rc.length) return { kind: 'columns', got: uc, expected: rc };
  const ur = (user?.rows ?? []).map((r) => r.map(norm));
  const rr = (ref?.rows ?? []).map((r) => r.map(norm));
  const count = (rows: string[][]) =>
    rows.reduce((m, r) => m.set(JSON.stringify(r), (m.get(JSON.stringify(r)) ?? 0) + 1), new Map<string, number>());
  const cu = count(ur);
  const cr = count(rr);
  let extra = 0;
  let missing = 0;
  for (const [k, n] of cu) extra += Math.max(0, n - (cr.get(k) ?? 0));
  for (const [k, n] of cr) missing += Math.max(0, n - (cu.get(k) ?? 0));
  if (extra || missing)
    return {
      kind: 'rows',
      got: ur.length,
      expected: rr.length,
      extra,
      missing,
      columns: uc,
    };
  if (orderCol !== null) {
    const u = ur.map((r) => r[orderCol]);
    const r = rr.map((x) => x[orderCol]);
    if (JSON.stringify(u) !== JSON.stringify(r)) {
      const asc = [...r].sort((a, b) => Number(a) - Number(b));
      return {
        kind: 'order',
        reversed: JSON.stringify(u) === JSON.stringify(asc),
      };
    }
  }
  return null;
}
function coachError(err: NonNullable<Exec['error']>, query: string): A.Coach {
  const st = err.sqlstate ?? '';
  const msg = err.message ?? '';
  const m = /column "([^"]+)" does not exist|no such column: ([^\s]+)/.exec(msg);
  if (st === '42703' && m) {
    const name = m[1] ?? m[2];
    const esc = name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    if ((content.ciudades as string[]).some((c) => c.toLowerCase() === name.toLowerCase()) || new RegExp(`=\\s*${esc}\\b`, 'i').test(query))
      return {
        expression: 'thinking',
        code: 'unquoted_text',
        text: `${engineKind} cree que «${name}» es el nombre de una columna. Cuando escribes un texto como valor, ¿con qué lo rodeas para que el motor sepa que es texto?`,
      };
    return {
      expression: 'thinking',
      code: 'unknown_column',
      text: `La columna «${name}» no existe en esa tabla. Abre el explorador: ¿cómo se llama exactamente la columna que buscas?`,
    };
  }
  if (st === '42P01') {
    const t = /relation "([^"]+)" does not exist|no such table: ([^\s]+)/.exec(msg);
    return {
      expression: 'thinking',
      code: 'unknown_table',
      text: `No hay ninguna tabla llamada «${t ? (t[1] ?? t[2]) : '?'}». Revisa el explorador: los nombres deben coincidir exactamente.`,
    };
  }
  if (st === '42601') {
    const near = /at or near "([^"]*)"|near "([^"]*)": syntax error/.exec(msg);
    const tok = near ? (near[1] ?? near[2]) : '';
    const extra = tok
      ? ' ¿Falta una coma entre columnas, o una palabra clave como FROM o WHERE?'
      : ' ¿Se ha quedado algo a medias al final?';
    return {
      expression: 'thinking',
      code: 'syntax',
      text: `Hay un error de sintaxis cerca de «${tok || 'el final'}».${extra}`,
    };
  }
  if (st === '22P02' || st === '42883')
    return {
      expression: 'thinking',
      code: 'types',
      text: 'Estás mezclando tipos: números con números y textos (entre comillas) con textos. ¿Qué tipo tiene la columna que comparas?',
    };
  if (st === '57014')
    return {
      expression: 'concerned',
      code: 'timeout',
      text: 'La consulta tardó demasiado y el laboratorio la canceló. ¿Estás pidiendo más datos de los necesarios?',
    };
  if (st === '42501')
    return {
      expression: 'concerned',
      code: 'permission',
      text: 'No tienes permiso para eso en este laboratorio. Céntrate en las tablas de la misión.',
    };
  return {
    expression: 'concerned',
    code: 'other',
    text: `${engineKind} ha devuelto un error: ${msg}. Léelo con calma: suele decir exactamente qué falla.`,
  };
}
function coachDiff(d: Json, ctx: Json = {}): A.Coach {
  if (d.kind === 'no_result')
    return {
      expression: 'thinking',
      code: 'no_result',
      text: 'Tu última instrucción no devuelve filas. La respuesta tiene que ser una consulta SELECT.',
    };
  if (d.kind === 'columns')
    return {
      expression: 'thinking',
      code: 'columns',
      text: `Devuelves ${d.got.length} columnas y el ticket pide ${d.expected.length}. Vuelve a leer qué datos necesita exactamente.`,
    };
  if (d.kind === 'rows') {
    if (ctx.ciudad && d.extra && d.columns?.length)
      return {
        expression: 'thinking',
        code: 'too_many',
        text: `Te sobran ${d.extra} filas. ¿Has comprobado las dos condiciones: la ciudad (${ctx.ciudad}) y el gasto mínimo?`,
      };
    if (d.extra && !d.missing)
      return {
        expression: 'thinking',
        code: 'too_many',
        text: `Te sobran ${d.extra} filas. ¿Qué condición falta en tu WHERE?`,
      };
    if (d.missing && !d.extra)
      return {
        expression: 'thinking',
        code: 'too_few',
        text: `Te faltan ${d.missing} filas. ¿Es tu condición demasiado estricta? Fíjate en el operador (>, >=) y en el valor.`,
      };
    return {
      expression: 'thinking',
      code: 'mismatch',
      text: `Hay diferencias: ${d.extra} filas que no deberían estar y ${d.missing} que faltan. Compara tus condiciones con el ticket.`,
    };
  }
  if (d.kind === 'order')
    return d.reversed
      ? {
          expression: 'thinking',
          code: 'order_dir',
          text: 'Las filas son correctas, pero están de menor a mayor. ¿Qué palabra invierte el orden?',
        }
      : {
          expression: 'thinking',
          code: 'order',
          text: 'Las filas son correctas, pero el orden no. ¿Has usado ORDER BY con la columna adecuada?',
        };
  return {
    expression: 'concerned',
    code: 'unknown',
    text: 'El resultado no coincide con lo que se pide.',
  };
}
async function grade(dataset: string, query: string, reference: string, orderCol: number | null, ctx?: Json) {
  const checks: { dataset: string; ok: boolean; coach: A.Coach | null }[] = [];
  for (const [i, seed] of SEEDS.entries()) {
    const label = i === 0 ? 'visible' : `oculto ${i}`;
    const schema = await provision(dataset, seed, 'grade');
    let ref: Exec;
    let user: Exec;
    try {
      ref = await run(schema, reference, 5000);
      user = await run(schema, query, 5000);
    } finally {
      await drop(schema);
    }
    if (!user.ok) {
      checks.push({
        dataset: label,
        ok: false,
        coach: coachError(user.error!, query),
      });
      break;
    }
    const diff = compare(user.result, ref.result, orderCol);
    checks.push({
      dataset: label,
      ok: !diff,
      coach: diff ? coachDiff(diff, ctx) : null,
    });
    if (diff) break;
  }
  const passed = checks.length === SEEDS.length && checks.every((c) => c.ok);
  return { passed, checks, coach: checks.find((c) => !c.ok)?.coach ?? null };
}

// ------------------------------------------------------------------------------------------------ mission content ---
const fill = (s: string, v: Json) => s.replaceAll('{ciudad}', v.ciudad).replaceAll('{umbral}', String(v.umbral));
const fillDeep = (o: any, v: Json): any =>
  typeof o === 'string'
    ? fill(o, v)
    : Array.isArray(o)
      ? o.map((x) => fillDeep(x, v))
      : o && typeof o === 'object'
        ? Object.fromEntries(Object.entries(o).map(([k, x]) => [k, fillDeep(x, v)]))
        : o;
const pick = <T>(a: T[]) => a[Math.floor(Math.random() * a.length)];
const HINT_COSTS = [100, 200, 300];
const M = content.mission;
const attempt = (id: string) => {
  const a = S.attempts[id];
  if (!a) throw new ApiError(404, 'attempt_not_found');
  return a;
};
const lab = (id: string) => {
  const l = labs.get(id);
  if (!l) throw new ApiError(404, 'lab_not_found');
  return l;
};

// --------------------------------------------------------------------------------------------------------- API ---
async function openLab(dataset: string): Promise<A.LabInfo> {
  if (!content.datasets[dataset]) throw new ApiError(404, 'dataset_not_found');
  if (labs.size >= 3) {
    const [oldest] = labs.keys();
    await drop(labs.get(oldest)!.schema);
    labs.delete(oldest);
  }
  const t0 = performance.now();
  const schema = await provision(dataset);
  const id = uid();
  labs.set(id, { schema, dataset, seed: content.visible_seed });
  return {
    id,
    dataset,
    engine: `${engineKind} (navegador)`,
    provision_ms: Math.round(performance.now() - t0),
  };
}

export const demoApi = {
  register: async (email: string, _password: string, display_name: string) => {
    S = {
      ...fresh(),
      user: {
        id: uid(),
        display_name: display_name || email.split('@')[0],
        is_guest: false,
        onboarded: false,
        email,
      },
    };
    save();
    return tokens();
  },
  login: async (email: string, _password: string) => {
    if (!S.user || S.user.email !== email) throw new ApiError(401, 'invalid_credentials');
    return tokens();
  },
  guest: async (display_name: string) => {
    S = {
      ...fresh(),
      user: { id: uid(), display_name, is_guest: true, onboarded: false },
    };
    save();
    return tokens();
  },
  upgrade: async (email: string, _password: string) => {
    need();
    S.user = { ...S.user!, is_guest: false, email };
    save();
    return { ok: true as const };
  },
  me: async () => profile(),
  deleteMe: async () => {
    S = fresh();
    save();
    return { ok: true as const };
  },
  onboarded: async () => {
    need().onboarded = true;
    save();
    return { ok: true as const };
  },
  map: async (): Promise<A.GameMap> => {
    need();
    return {
      threshold: THRESHOLD,
      territories: TERR.map((t) => {
        const nodes = t.nodes.map((n: Json) => ({
          id: n.id,
          kind: n.kind,
          title: n.title,
          minutes: n.minutes,
          company: n.company ?? null,
          ...nodeState(n),
        }));
        const unlocked = t.id === 'sql-city';
        return {
          id: t.id,
          name: t.name,
          tagline: t.tagline,
          accent: t.accent,
          unlocked,
          stage: t.stage,
          progress: [nodes.filter((n: Json) => n.state === 'completed' || n.state === 'mastered').length, nodes.length] as [number, number],
          nodes,
          lock_reason: unlocked ? null : `Se abrirá en la etapa ${t.stage} del desarrollo, tras dominar los territorios anteriores.`,
        };
      }),
    };
  },
  lesson: async (id: string): Promise<A.Lesson> => {
    need();
    const l = content.lessons[id];
    if (!l) throw new ApiError(404, 'lesson_not_found');
    await boot().catch(() => {}); // know which engine runs the labs before the lesson names it
    return byEngine(l);
  },
  check: async (lessonId: string, stepId: string, answer: unknown): Promise<A.CheckResult> => {
    need();
    const key = KEYS[`${lessonId}:${stepId}`];
    if (!key) throw new ApiError(404, 'step_not_found');
    const step = content.lessons[lessonId].steps.find((s: Json) => s.id === stepId);
    let out: A.CheckResult;
    if (['tap_column', 'tap_row', 'choice'].includes(step.type)) {
      const ans = String(answer);
      const ok = ans === key.answer;
      out = {
        correct: ok,
        expression: ok ? 'happy' : 'thinking',
        text: ok ? (key.right ?? '¡Exacto!') : (key.feedback?.[ans] ?? key.wrong ?? 'No es esa. Vuelve a mirar con calma.'),
      };
    } else if (step.type === 'builder') {
      const a = (answer ?? {}) as Json;
      const cols = (a.columns ?? []).filter((c: string) => step.columns.includes(c));
      const ok = JSON.stringify(cols) === '["nombre"]' && a.value === 'Sevilla';
      const text = ok
        ? '¡Perfecto! El motor ha recorrido todas las filas y se ha quedado solo con las de Sevilla.'
        : a.value !== 'Sevilla'
          ? 'Mira la condición: ¿qué ciudad pide el reto?'
          : !cols.includes('nombre')
            ? 'Necesitas la columna con el nombre del cliente.'
            : 'Casi: el reto pide solo los nombres. Quita las columnas que sobran.';
      out = { correct: ok, expression: ok ? 'happy' : 'thinking', text };
    } else {
      if (typeof answer !== 'string' || answer.length > 10000) throw new ApiError(422, 'invalid_answer');
      const g = await grade(key.dataset, answer, key.reference, key.order_col);
      const coach = g.coach ?? {
        expression: 'happy' as const,
        text: '¡Correcto! Lo he comprobado en PostgreSQL y en dos bases de datos ocultas con otros clientes.',
      };
      out = {
        correct: g.passed,
        expression: coach.expression,
        text: coach.text,
        checks: g.checks.map((c) => ({ dataset: c.dataset, ok: c.ok })),
      };
    }
    const k = `${lessonId}:${stepId}`;
    const prev = S.answers[k];
    const tries = (prev?.tries ?? 0) + 1;
    S.answers[k] = { tries, correct: !!prev?.correct || out.correct };
    if (!prev?.correct) evidence(key.competencies, out.correct, tries === 1 ? 0.5 : 0.3);
    save();
    return out;
  },
  completeLesson: async (id: string) => {
    need();
    const missing = Object.keys(KEYS).filter((k) => k.startsWith(`${id}:`) && !S.answers[k]?.correct);
    if (missing.length) throw new ApiError(409, { code: 'steps_pending', steps: missing });
    const first = !S.done[id];
    S.done[id] = {
      completed_at: S.done[id]?.completed_at ?? new Date().toISOString(),
      plays: (S.done[id]?.plays ?? 0) + 1,
    };
    const xp = first ? 120 : 20;
    S.xp += xp;
    const achievements = unlock('first_lesson') ? [{ code: 'first_lesson', title: content.achievements.first_lesson[0] }] : [];
    save();
    return { xp, achievements };
  },
  createLab: async (dataset: string) => (need(), openLab(dataset)),
  execute: async (labId: string, sql: string): Promise<Exec> => {
    need();
    const l = lab(labId);
    const res = await run(l.schema, sql);
    const att = Object.values(S.attempts).find((a) => a.lab_id === labId && !a.finished);
    if (att) {
      att.runs += 1;
      att.errors += res.ok ? 0 : 1;
      att.explored = att.explored || (res.ok && !!res.result && sql.includes('*'));
    }
    if (res.ok && unlock('first_query'))
      res.achievement = {
        code: 'first_query',
        title: content.achievements.first_query[0],
      };
    if (!res.ok && res.error) res.coach = coachError(res.error, sql);
    res.engine = engineKind;
    save();
    return res;
  },
  schema: async (labId: string) => {
    need();
    const l = lab(labId);
    const r =
      engineKind === 'SQLite'
        ? await (async () => (await boot(), post({ kind: 'schema', schema: l.schema }, true)))()
        : await run(
            l.schema,
            `SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull,
              EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid = c.oid AND i.indisprimary AND a.attnum = ANY(i.indkey)),
              c.reltuples::bigint
       FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
       JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
       WHERE n.nspname = current_schema() AND c.relkind IN ('r','p','v','m') ORDER BY c.relname, a.attnum`,
            2000,
          );
    const tables = new Map<string, A.TableInfo>();
    for (const [t, col, type, nn, pk, rows] of (r.result?.rows ?? []) as any[]) {
      if (!tables.has(t))
        tables.set(t, {
          name: t,
          rows: Math.max(Number(rows), 0),
          columns: [],
        });
      tables.get(t)!.columns.push({ name: col, type, not_null: nn, pk });
    }
    return { tables: [...tables.values()] };
  },
  resetLab: async (labId: string) => {
    need();
    const l = lab(labId);
    await admin(seedScript(l.schema, l.dataset, l.seed));
    return { ok: true as const };
  },
  deleteLab: async (labId: string) => {
    const l = labs.get(labId);
    if (l) {
      labs.delete(labId);
      await drop(l.schema);
    }
    return { ok: true as const };
  },
  startMission: async (id: string): Promise<A.MissionStart> => {
    need();
    if (id !== M.id) throw new ApiError(404, 'mission_not_found');
    const st = nodeState(NODES[id]);
    if (st.state === 'locked')
      throw new ApiError(403, {
        code: 'locked',
        requirements: st.requirements,
      });
    let v: Json;
    do v = { ciudad: pick(M.variants.ciudad), umbral: pick(M.variants.umbral) };
    while (S.lastVariant && v.ciudad === S.lastVariant.ciudad && v.umbral === S.lastVariant.umbral);
    S.lastVariant = v;
    const l = await openLab(M.dataset);
    const aid = uid();
    S.attempts[aid] = {
      id: aid,
      variant: v,
      lab_id: l.id,
      started_at: Date.now(),
      meeting_choice: null,
      hints_used: 0,
      runs: 0,
      errors: 0,
      explored: false,
      submissions: 0,
      finished: false,
      passed: false,
    };
    save();
    const brief = fillDeep(content.brief_template, v);
    brief.ticket = `GR-${1040 + Math.floor(v.umbral / 100)}`;
    return {
      attempt_id: aid,
      lab: l,
      mission: {
        id: M.id,
        title: M.title,
        company: M.company,
        time_limit_s: M.time_limit_s,
        budget: M.budget,
        people: M.people,
        competencies: M.competencies,
      },
      brief,
      hint_costs: HINT_COSTS,
    };
  },
  meeting: async (attemptId: string, choice: string): Promise<A.Coach> => {
    const a = attempt(attemptId);
    const fb = content.meeting_feedback[choice];
    if (!fb) throw new ApiError(422, 'invalid_choice');
    a.meeting_choice ??= choice;
    save();
    return { expression: fb[0], text: fb[1] };
  },
  hint: async (attemptId: string): Promise<A.Hint> => {
    const a = attempt(attemptId);
    if (a.finished) throw new ApiError(409, 'attempt_finished');
    if (a.hints_used >= content.hints.length) throw new ApiError(409, 'no_more_hints');
    const lvl = a.hints_used;
    a.hints_used += 1;
    save();
    return {
      level: lvl + 1,
      of: content.hints.length,
      cost: HINT_COSTS[lvl],
      expression: 'thinking',
      text: fill(content.hints[lvl], a.variant),
    };
  },
  submit: async (attemptId: string, sql: string): Promise<A.SubmitResult> => {
    const a = attempt(attemptId);
    if (a.finished) throw new ApiError(409, 'attempt_finished');
    a.submissions += 1;
    const v = a.variant;
    const g = await grade(M.dataset, sql, fill(content.reference_template, v), 2, v);
    const comps: string[] = M.competencies;
    const hints = a.hints_used;
    const checks = g.checks.map((c) => ({ dataset: c.dataset, ok: c.ok }));
    if (!g.passed) {
      evidence(comps, false, hints === 0 ? 1 : 0.5);
      save();
      return { passed: false, coach: g.coach!, checks, budget_penalty: 50 };
    }
    const elapsed = (Date.now() - a.started_at) / 1000;
    const spent = HINT_COSTS.slice(0, hints).reduce((s, x) => s + x, 0) + 50 * (a.submissions - 1);
    const t = elapsed <= M.time_limit_s ? 15 : Math.max(0, Math.round(15 * (1 - (elapsed - M.time_limit_s) / M.time_limit_s)));
    const b = Math.round((15 * Math.max(0, M.budget - spent)) / M.budget);
    const proc: [string, boolean][] = [
      ['Exploraste la tabla antes de resolver', !!a.explored || a.meeting_choice === 'explore'],
      ['Aclaraste requisitos con el cliente', a.meeting_choice === 'ask'],
      ['Probaste la consulta antes de entregarla', a.runs >= 1],
      ['Sin pistas', hints === 0],
    ];
    const score = Math.min(100, 50 + t + b + 5 * proc.filter((p) => p[1]).length);
    const gradeL = score >= 95 ? 'A+' : score >= 88 ? 'A' : score >= 78 ? 'B' : score >= 68 ? 'C' : 'D';
    Object.assign(a, { finished: true, passed: true, grade: gradeL, score });
    evidence(comps, true, [1.0, 0.7, 0.4, 0.2][Math.min(hints, 3)]);
    const prev = S.done[M.id];
    const first = !prev?.completed_at;
    const better = (prev?.best_score ?? 0) < score;
    S.done[M.id] = {
      completed_at: prev?.completed_at ?? new Date().toISOString(),
      plays: (prev?.plays ?? 0) + 1,
      best_grade: better ? gradeL : prev?.best_grade,
      best_score: Math.max(prev?.best_score ?? 0, score),
    };
    const xp = Math.round((first ? 200 : 60) * (1 - 0.15 * hints)) + score;
    S.xp += xp;
    const won = (
      [
        ['first_mission', true],
        ['no_hints', hints === 0],
        ['debugger', a.errors > 0 || a.submissions > 1],
        ['careful', !!a.explored || a.meeting_choice === 'explore'],
      ] as [string, boolean][]
    )
      .filter(([code, cond]) => cond && unlock(code))
      .map(([code]) => achRef(code));
    save();
    return {
      passed: true,
      grade: gradeL,
      score,
      xp,
      elapsed_s: Math.round(elapsed),
      spent,
      budget: M.budget,
      time_limit_s: M.time_limit_s,
      procedure: proc.map(([label, ok]) => ({ label, ok })),
      checks,
      mastery: Object.fromEntries(comps.map((c) => [c, Math.round((S.mastery[c]?.p_known ?? 0) * 1000) / 1000])),
      threshold: THRESHOLD,
      hints_used: hints,
      achievements: won,
      coach: {
        expression: 'celebrate',
        text: `¡Misión cumplida! Laura ya tiene su lista. Lo comprobé en tu base de datos y en dos ocultas: nota ${gradeL}.`,
      },
    };
  },
};
