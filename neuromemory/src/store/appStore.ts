import { create } from 'zustand';
import type { CategoryId } from '../domain/core/types';
import type { CategoryProgress } from '../domain/difficulty/adaptive';
import { DEFAULT_SETTINGS, type AppSettings } from '../domain/settings';
import type { Repository } from '../data/repository';

interface AppState {
  repo: Repository | null;
  ready: boolean;
  error: string | null;
  settings: AppSettings;
  progress: Partial<Record<CategoryId, CategoryProgress>>;
  /** Se incrementa cada vez que cambian los datos persistidos (para refrescar pantallas). */
  dataVersion: number;
  init(open: () => Promise<Repository>): Promise<void>;
  updateSettings(patch: Partial<AppSettings>): Promise<void>;
  reloadProgress(): Promise<void>;
  bumpData(): void;
}

export const useAppStore = create<AppState>((set, get) => ({
  repo: null,
  ready: false,
  error: null,
  settings: DEFAULT_SETTINGS,
  progress: {},
  dataVersion: 0,

  async init(open) {
    try {
      const repo = await open();
      const [settings, progress] = await Promise.all([repo.getSettings(), repo.getProgress()]);
      set({ repo, settings, progress, ready: true, error: null });
    } catch (e) {
      set({ error: e instanceof Error ? e.message : String(e), ready: false });
    }
  },

  async updateSettings(patch) {
    const repo = get().repo;
    const next = { ...get().settings, ...patch };
    set({ settings: next });
    if (repo) set({ settings: await repo.saveSettings(next) });
  },

  async reloadProgress() {
    const repo = get().repo;
    if (repo) set({ progress: await repo.getProgress() });
  },

  bumpData() {
    set((s) => ({ dataVersion: s.dataVersion + 1 }));
  },
}));

export function requireRepo(): Repository {
  const repo = useAppStore.getState().repo;
  if (!repo) throw new Error('La base de datos aún no está lista.');
  return repo;
}
