import type { Rng } from '../core/rng';
import type { Stimulus } from '../core/types';

export interface ColorDef {
  id: string;
  name: string;
  hex: string;
  /** Tono 0..360, saturación y luminosidad 0..100: permite medir similitud. */
  h: number;
  s: number;
  l: number;
}

/**
 * Paleta de colores de estímulo. Se eligió para que los colores base sean muy
 * distinguibles y existan "vecinos" cercanos que funcionen como distractores difíciles.
 */
export const COLORS: readonly ColorDef[] = [
  { id: 'red', name: 'Rojo', hex: '#E5484D', h: 358, s: 75, l: 59 },
  { id: 'crimson', name: 'Carmesí', hex: '#B4233A', h: 351, s: 67, l: 42 },
  { id: 'coral', name: 'Coral', hex: '#FF7F66', h: 10, s: 100, l: 70 },
  { id: 'orange', name: 'Naranja', hex: '#F2811D', h: 28, s: 89, l: 53 },
  { id: 'amber', name: 'Ámbar', hex: '#FFB224', h: 39, s: 100, l: 57 },
  { id: 'yellow', name: 'Amarillo', hex: '#F5D90A', h: 53, s: 92, l: 50 },
  { id: 'lime', name: 'Lima', hex: '#99D52A', h: 81, s: 67, l: 50 },
  { id: 'green', name: 'Verde', hex: '#30A46C', h: 151, s: 55, l: 41 },
  { id: 'forest', name: 'Bosque', hex: '#1E6B47', h: 152, s: 56, l: 27 },
  { id: 'mint', name: 'Menta', hex: '#5CD6B0', h: 161, s: 60, l: 60 },
  { id: 'teal', name: 'Turquesa', hex: '#12A594', h: 173, s: 80, l: 36 },
  { id: 'cyan', name: 'Cian', hex: '#2EBDE5', h: 193, s: 77, l: 54 },
  { id: 'sky', name: 'Celeste', hex: '#7CC4FA', h: 206, s: 92, l: 73 },
  { id: 'blue', name: 'Azul', hex: '#3E63DD', h: 226, s: 70, l: 55 },
  { id: 'navy', name: 'Marino', hex: '#22346E', h: 226, s: 53, l: 28 },
  { id: 'indigo', name: 'Índigo', hex: '#5B5BD6', h: 240, s: 60, l: 60 },
  { id: 'violet', name: 'Violeta', hex: '#8E4EC6', h: 272, s: 51, l: 54 },
  { id: 'lavender', name: 'Lavanda', hex: '#B9A3E8', h: 259, s: 60, l: 77 },
  { id: 'magenta', name: 'Magenta', hex: '#D6409F', h: 322, s: 65, l: 55 },
  { id: 'pink', name: 'Rosa', hex: '#F5A2C8', h: 332, s: 81, l: 80 },
  { id: 'brown', name: 'Marrón', hex: '#8D5B3A', h: 24, s: 42, l: 39 },
  { id: 'sand', name: 'Arena', hex: '#D4B483', h: 37, s: 49, l: 67 },
  { id: 'gray', name: 'Gris', hex: '#8B8D98', h: 232, s: 6, l: 57 },
  { id: 'black', name: 'Negro', hex: '#1C1D22', h: 230, s: 10, l: 12 },
  { id: 'white', name: 'Blanco', hex: '#F4F4F5', h: 240, s: 5, l: 96 },
];

/** Colores "base" muy distinguibles para niveles iniciales. */
export const BASE_COLOR_IDS = [
  'red',
  'orange',
  'yellow',
  'green',
  'blue',
  'violet',
  'pink',
  'brown',
  'cyan',
  'black',
  'white',
  'gray',
] as const;

const byId = new Map(COLORS.map((c) => [c.id, c]));

export function getColor(id: string): ColorDef {
  const c = byId.get(id);
  if (!c) throw new Error(`Color desconocido: ${id}`);
  return c;
}

export function colorStimulus(c: ColorDef): Stimulus & { kind: 'color' } {
  return { kind: 'color', key: `c:${c.id}`, colorId: c.id, hex: c.hex, name: c.name };
}

/** Distancia perceptual aproximada (0 = idénticos, ~1 = opuestos). */
export function colorDistance(a: ColorDef, b: ColorDef): number {
  const dh = Math.min(Math.abs(a.h - b.h), 360 - Math.abs(a.h - b.h)) / 180;
  const ds = Math.abs(a.s - b.s) / 100;
  const dl = Math.abs(a.l - b.l) / 100;
  // El tono pesa menos cuando la saturación es baja (grises, blanco, negro).
  const satWeight = Math.min(a.s, b.s) / 100;
  return Math.min(1, Math.sqrt((dh * satWeight) ** 2 * 1.6 + ds ** 2 * 0.4 + dl ** 2 * 1.2));
}

/**
 * Conjunto de colores para un ejercicio. Con `similarity` alta, los colores se
 * eligen de un vecindario cercano (más difícil distinguirlos).
 */
export function pickColors(rng: Rng, count: number, similarity: number): ColorDef[] {
  const pool = similarity < 0.35 ? COLORS.filter((c) => (BASE_COLOR_IDS as readonly string[]).includes(c.id)) : COLORS;
  if (count > pool.length) return rng.sample(COLORS, Math.min(count, COLORS.length));
  if (similarity < 0.5) return rng.sample(pool, count);
  // Vecindario: semilla aleatoria y los más cercanos a ella, con algo de ruido.
  const seed = rng.pick(pool);
  const ranked = pool
    .map((c) => ({ c, d: colorDistance(seed, c) + rng.next() * (1 - similarity) * 0.6 }))
    .sort((x, y) => x.d - y.d);
  return rng.shuffle(ranked.slice(0, count).map((r) => r.c));
}

/** Distractores para `targets`: cuanto mayor `similarity`, más parecidos a ellos. */
export function pickColorDistractors(
  rng: Rng,
  targets: readonly ColorDef[],
  count: number,
  similarity: number,
): ColorDef[] {
  const targetIds = new Set(targets.map((t) => t.id));
  const candidates = COLORS.filter((c) => !targetIds.has(c.id));
  const ranked = candidates
    .map((c) => {
      const nearest = Math.min(...targets.map((t) => colorDistance(t, c)));
      // similarity 1 → preferir los más cercanos; 0 → preferir los más lejanos
      const score = similarity * nearest + (1 - similarity) * (1 - nearest) + rng.next() * 0.15;
      return { c, score };
    })
    .sort((a, b) => a.score - b.score);
  return ranked.slice(0, Math.min(count, ranked.length)).map((r) => r.c);
}
