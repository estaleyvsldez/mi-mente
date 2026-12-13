import { create } from 'zustand';
import type { SessionConfig } from '../domain/modes/planner';
import type { StoredSession } from '../data/repository';
import {
  completeRound,
  finishSession,
  resumeSession,
  startSession,
  type CompletedRound,
  type FinishedSession,
  type RoundInput,
  type SessionRuntime,
} from '../features/session/sessionEngine';
import { requireRepo, useAppStore } from './appStore';

interface SessionState {
  runtime: SessionRuntime | null;
  completed: CompletedRound[];
  finished: FinishedSession | null;
  busy: boolean;
  error: string | null;
  start(config: SessionConfig): Promise<void>;
  resume(stored: StoredSession): Promise<void>;
  submit(input: RoundInput): Promise<CompletedRound | null>;
  /** Cierra la sesión (completa o interrumpida por el usuario). */
  finish(): Promise<void>;
  clear(): void;
}

function message(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

export const useSessionStore = create<SessionState>((set, get) => ({
  runtime: null,
  completed: [],
  finished: null,
  busy: false,
  error: null,

  async start(config) {
    set({ busy: true, error: null, completed: [], finished: null, runtime: null });
    try {
      const repo = requireRepo();
      // Una sesión anterior que quedara activa se cierra para no mezclar datos.
      const active = await repo.getActiveSession();
      if (active) await repo.discardSession(active.id);
      set({ runtime: await startSession(repo, config), busy: false });
    } catch (e) {
      set({ busy: false, error: message(e) });
    }
  },

  async resume(stored) {
    set({ busy: true, error: null, completed: [], finished: null });
    try {
      set({ runtime: await resumeSession(requireRepo(), stored), busy: false });
    } catch (e) {
      set({ busy: false, error: message(e) });
    }
  },

  async submit(input) {
    const runtime = get().runtime;
    if (!runtime || get().busy) return null;
    set({ busy: true, error: null });
    try {
      const repo = requireRepo();
      const history = await repo.allRounds();
      const result = await completeRound(repo, runtime, input, history);
      set((s) => ({ runtime: result.runtime, completed: [...s.completed, result.completed], busy: false }));
      const app = useAppStore.getState();
      await app.reloadProgress();
      app.bumpData();
      return result.completed;
    } catch (e) {
      set({ busy: false, error: message(e) });
      return null;
    }
  },

  async finish() {
    const runtime = get().runtime;
    if (!runtime) return;
    set({ busy: true });
    try {
      const finished = await finishSession(requireRepo(), runtime);
      set({ finished, busy: false });
      useAppStore.getState().bumpData();
    } catch (e) {
      set({ busy: false, error: message(e) });
    }
  },

  clear() {
    set({ runtime: null, completed: [], finished: null, busy: false, error: null });
  },
}));
