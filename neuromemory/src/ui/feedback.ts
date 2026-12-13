import { createAudioPlayer, setAudioModeAsync, type AudioPlayer } from 'expo-audio';
import * as Haptics from 'expo-haptics';
import { Platform } from 'react-native';
import { useAppStore } from '../store/appStore';

export type SoundName = 'tick' | 'tap' | 'correct' | 'wrong' | 'complete';

const SOURCES: Record<SoundName, number> = {
  tick: require('../../assets/sounds/tick.wav'),
  tap: require('../../assets/sounds/tap.wav'),
  correct: require('../../assets/sounds/correct.wav'),
  wrong: require('../../assets/sounds/wrong.wav'),
  complete: require('../../assets/sounds/complete.wav'),
};

const players: Partial<Record<SoundName, AudioPlayer>> = {};
let audioModeSet = false;

function player(name: SoundName): AudioPlayer | null {
  try {
    if (!audioModeSet) {
      audioModeSet = true;
      // Respeta el interruptor de silencio del iPhone y no interrumpe otra música.
      setAudioModeAsync({ playsInSilentMode: false, interruptionMode: 'mixWithOthers' }).catch(() => undefined);
    }
    if (!players[name]) players[name] = createAudioPlayer(SOURCES[name]);
    return players[name]!;
  } catch {
    return null;
  }
}

/** Reproduce un sonido si el usuario los tiene activados. */
export function playSound(name: SoundName): void {
  if (!useAppStore.getState().settings.sounds) return;
  const p = player(name);
  if (!p) return;
  try {
    p.seekTo(0);
    p.play();
  } catch {
    // Un fallo de audio nunca debe interrumpir el entrenamiento.
  }
}

export type HapticKind = 'light' | 'medium' | 'success' | 'error' | 'selection';

export function haptic(kind: HapticKind): void {
  if (!useAppStore.getState().settings.haptics || Platform.OS === 'web') return;
  const run = () => {
    switch (kind) {
      case 'light':
        return Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
      case 'medium':
        return Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);
      case 'success':
        return Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
      case 'error':
        return Haptics.notificationAsync(Haptics.NotificationFeedbackType.Error);
      case 'selection':
        return Haptics.selectionAsync();
    }
  };
  run().catch(() => undefined);
}
