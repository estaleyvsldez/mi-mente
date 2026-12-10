import Constants from 'expo-constants';
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

import { demoApi, DEMO, engineName as demoEngine } from './demo/local';

/** The SQL engine the labs run on: PostgreSQL, or SQLite in the browser demo when PostgreSQL cannot be downloaded. */
export const engineName = (): string => (DEMO ? demoEngine() : 'PostgreSQL');
import { ApiError } from './errors';
import type * as A from './types';

export { ApiError };

const extra = (Constants.expoConfig?.extra ?? {}) as { apiUrl?: string };
export const API_URL: string = (process.env.EXPO_PUBLIC_API_URL as string | undefined) ?? extra.apiUrl ?? 'http://localhost:8000';

const KEY = 'dm.tokens';
type Tokens = { access_token: string; refresh_token: string };

// Tokens live in the iOS Keychain. On web (development preview only) they fall back to localStorage.
let memory: string | null = null;
const webGet = () => {
  try {
    return globalThis.localStorage?.getItem(KEY) ?? memory;
  } catch {
    return memory;
  }
};
const store = {
  async get(): Promise<Tokens | null> {
    const raw = Platform.OS === 'web' ? webGet() : await SecureStore.getItemAsync(KEY);
    return raw ? (JSON.parse(raw) as Tokens) : null;
  },
  async set(t: Tokens | null) {
    if (Platform.OS === 'web') {
      memory = t ? JSON.stringify(t) : null;
      try {
        if (t) globalThis.localStorage?.setItem(KEY, memory!);
        else globalThis.localStorage?.removeItem(KEY);
      } catch {
        /* storage blocked (private mode, sandboxed frame): keep the session in memory */
      }
      return;
    }
    if (t) await SecureStore.setItemAsync(KEY, JSON.stringify(t));
    else await SecureStore.deleteItemAsync(KEY);
  },
};

let tokens: Tokens | null = null;
let onLogout: (() => void) | null = null;


export async function loadTokens() {
  tokens = await store.get();
  return tokens != null;
}
export async function setTokens(t: Tokens | null) {
  tokens = t;
  await store.set(t);
}
export function setLogoutHandler(fn: () => void) {
  onLogout = fn;
}

let refreshing: Promise<boolean> | null = null;
async function refresh(): Promise<boolean> {
  if (!tokens) return false;
  refreshing ??= (async () => {
    try {
      const r = await fetch(`${API_URL}/v1/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: tokens!.refresh_token }),
      });
      if (!r.ok) return false;
      await setTokens(await r.json());
      return true;
    } catch {
      return false;
    } finally {
      setTimeout(() => (refreshing = null), 0);
    }
  })();
  return refreshing;
}

async function req<T>(method: string, path: string, body?: unknown, retry = true): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`${API_URL}${path}`, {
      method,
      headers: { 'Content-Type': 'application/json', ...(tokens ? { Authorization: `Bearer ${tokens.access_token}` } : {}) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'Sin conexión con el servidor. Comprueba tu red.');
  }
  if (r.status === 401 && retry && tokens && !path.startsWith('/v1/auth/')) {
    if (await refresh()) return req<T>(method, path, body, false);
    await setTokens(null);
    onLogout?.();
  }
  const data = r.status === 204 ? null : await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, (data as { detail?: unknown } | null)?.detail ?? data);
  return data as T;
}

const realApi = {
  register: (email: string, password: string, display_name: string) =>
    req<Tokens>('POST', '/v1/auth/register', { email, password, display_name }),
  login: (email: string, password: string) => req<Tokens>('POST', '/v1/auth/login', { email, password }),
  guest: (display_name: string) => req<Tokens>('POST', '/v1/auth/guest', { display_name }),
  upgrade: (email: string, password: string) => req<{ ok: true }>('POST', '/v1/auth/upgrade', { email, password }),
  me: () => req<A.Profile>('GET', '/v1/me'),
  deleteMe: () => req<{ ok: true }>('DELETE', '/v1/me'),
  onboarded: () => req<{ ok: true }>('POST', '/v1/me/onboarded'),
  map: () => req<A.GameMap>('GET', '/v1/map'),
  lesson: (id: string) => req<A.Lesson>('GET', `/v1/lessons/${id}`),
  check: (id: string, step_id: string, answer: unknown) => req<A.CheckResult>('POST', `/v1/lessons/${id}/check`, { step_id, answer }),
  completeLesson: (id: string) => req<{ xp: number; achievements: A.AchievementRef[] }>('POST', `/v1/lessons/${id}/complete`),
  createLab: (dataset: string) => req<A.LabInfo>('POST', '/v1/labs', { dataset }),
  execute: (lab: string, sql: string) => req<A.ExecResult>('POST', `/v1/labs/${lab}/execute`, { sql }),
  schema: (lab: string) => req<{ tables: A.TableInfo[] }>('GET', `/v1/labs/${lab}/schema`),
  resetLab: (lab: string) => req<{ ok: true }>('POST', `/v1/labs/${lab}/reset`),
  deleteLab: (lab: string) => req<{ ok: true }>('DELETE', `/v1/labs/${lab}`),
  startMission: (id: string) => req<A.MissionStart>('POST', `/v1/missions/${id}/start`),
  meeting: (attempt: string, choice: string) => req<A.Coach>('POST', `/v1/missions/attempts/${attempt}/meeting`, { choice }),
  hint: (attempt: string) => req<A.Hint>('POST', `/v1/missions/attempts/${attempt}/hint`),
  submit: (attempt: string, sql: string) => req<A.SubmitResult>('POST', `/v1/missions/attempts/${attempt}/submit`, { sql }),
  startExam: (id: string) => req<A.ExamStart>('POST', `/v1/exams/${id}/start`),
  examAnswer: (attempt: string, task_id: string, sql: string) =>
    req<A.ExamAnswerResult>('POST', `/v1/exams/attempts/${attempt}/answer`, { task_id, sql }),
  finishExam: (attempt: string) => req<A.ExamResult>('POST', `/v1/exams/attempts/${attempt}/finish`),
};

/** In the demo build (EXPO_PUBLIC_DEMO=1) every call goes to real PostgreSQL running in the browser instead of the API. */
export const api: typeof realApi = DEMO ? (demoApi as unknown as typeof realApi) : realApi;

export function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    const d = e.detail as unknown;
    const code = typeof d === 'string' ? d : (d as { code?: string } | null)?.code;
    const map: Record<string, string> = {
      invalid_credentials: 'Email o contraseña incorrectos.',
      email_taken: 'Ese email ya tiene una cuenta.',
      rate_limited: 'Demasiadas peticiones seguidas. Espera unos segundos.',
      locked: 'Aún no has desbloqueado esto.',
      lab_not_found: 'El laboratorio ha caducado. Vuelve a abrirlo.',
      internal_error: 'Algo ha fallado en el servidor.',
    };
    if (code && map[code]) return map[code];
    if (e.status === 0) return String(e.detail);
    if (e.status === 422) return 'Revisa los datos introducidos.';
    return code ?? `Error ${e.status}`;
  }
  return 'Error inesperado.';
}
