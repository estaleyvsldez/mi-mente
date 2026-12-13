/**
 * Generador pseudoaleatorio determinista (mulberry32).
 * Toda la generación de ejercicios usa una semilla explícita: así un ejercicio
 * puede reproducirse exactamente (historial, desafío diario, modo evaluación, pruebas).
 */
export interface Rng {
  /** Número en [0, 1). */
  next(): number;
  /** Entero en [min, max] (ambos incluidos). */
  int(min: number, max: number): number;
  pick<T>(items: readonly T[]): T;
  shuffle<T>(items: readonly T[]): T[];
  /** `count` elementos distintos (sin reemplazo). */
  sample<T>(items: readonly T[], count: number): T[];
  chance(probability: number): boolean;
  /** Semilla derivada para sub-generadores independientes. */
  fork(label: string): Rng;
  readonly seed: number;
}

export function hashString(input: string): number {
  // FNV-1a 32 bits
  let h = 0x811c9dc5;
  for (let i = 0; i < input.length; i++) {
    h ^= input.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return h >>> 0;
}

export function createRng(seed: number | string): Rng {
  const initial = typeof seed === 'string' ? hashString(seed) : seed >>> 0;
  let state = initial || 0x9e3779b9;

  const next = (): number => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };

  const rng: Rng = {
    seed: initial,
    next,
    int(min, max) {
      if (max < min) throw new RangeError(`int(): max (${max}) < min (${min})`);
      return min + Math.floor(next() * (max - min + 1));
    },
    pick(items) {
      if (items.length === 0) throw new RangeError('pick(): lista vacía');
      return items[Math.floor(next() * items.length)];
    },
    shuffle(items) {
      const copy = items.slice();
      for (let i = copy.length - 1; i > 0; i--) {
        const j = Math.floor(next() * (i + 1));
        [copy[i], copy[j]] = [copy[j], copy[i]];
      }
      return copy;
    },
    sample(items, count) {
      if (count > items.length) {
        throw new RangeError(`sample(): se piden ${count} de ${items.length}`);
      }
      return rng.shuffle(items).slice(0, count);
    },
    chance(probability) {
      return next() < probability;
    },
    fork(label) {
      return createRng(hashString(`${initial}:${label}`));
    },
  };
  return rng;
}

/** Semilla nueva no determinista para ejercicios libres. */
export function randomSeed(): number {
  return Math.floor(Math.random() * 0xffffffff) >>> 0;
}
