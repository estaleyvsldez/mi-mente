import { router } from 'expo-router';
import { randomSeed } from '../../domain/core/rng';
import type { CategoryId, ModeId } from '../../domain/core/types';
import type { SessionConfig } from '../../domain/modes/planner';
import { dayKey } from '../../domain/stats/dates';
import type { StoredSession } from '../../data/repository';
import { useAppStore } from '../../store/appStore';
import { useSessionStore } from '../../store/sessionStore';

export function baseConfig(mode: ModeId, category: CategoryId | null = null): SessionConfig {
  const settings = useAppStore.getState().settings;
  return {
    mode,
    category,
    typeId: null,
    rounds: mode === 'free' ? settings.defaultRounds : null,
    difficulty: { kind: 'adaptive' },
    autoSpeed: settings.autoSpeed,
    exposureOverrideMs: null,
    options: {},
    seed: randomSeed(),
    dateKey: mode === 'daily' ? dayKey(Date.now()) : undefined,
  };
}

/** Inicia una sesión y abre la pantalla de ejercicio. */
export async function launchSession(config: SessionConfig): Promise<void> {
  const cfg = { ...config, seed: config.seed || randomSeed(), dateKey: config.mode === 'daily' ? dayKey(Date.now()) : config.dateKey };
  await useSessionStore.getState().start(cfg);
  if (useSessionStore.getState().runtime) router.push('/session');
}

export async function resumeStoredSession(stored: StoredSession): Promise<void> {
  await useSessionStore.getState().resume(stored);
  if (useSessionStore.getState().runtime) router.push('/session');
}
