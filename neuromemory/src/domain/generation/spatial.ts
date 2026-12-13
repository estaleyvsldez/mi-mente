import type { Rng } from '../core/rng';
import type { ExerciseTypeId, GridCellDisplay, PresentationStep, Question, Stimulus } from '../core/types';
import { colorStimulus, COLORS, pickColors } from '../content/colors';
import { pickPictograms, pictogramStimulus, pictogramsIn } from '../content/pictograms';
import { pickWordDistractors, pickWords, wordStimulus } from '../content/words';
import { placementTask, poolFor } from './images';
import { randomDigits } from './numbers';
import {
  cellStimulus,
  type Generator,
  inOrder,
  numberStimulus,
  orderLabel,
  simultaneousDuration,
  singleStep,
} from './shared';

function spatialSide(count: number): number {
  if (count <= 3) return 3;
  if (count <= 6) return 4;
  if (count <= 9) return 5;
  return 6;
}

function highlightGrid(side: number, highlighted: readonly number[]): GridCellDisplay[] {
  const set = new Set(highlighted);
  return Array.from({ length: side * side }, (_, index) => ({ index, highlight: set.has(index) }));
}

/** Ruta de `length` casillas contiguas (4-vecindad) sin repetir casillas. */
export function randomRoute(rng: Rng, side: number, length: number): number[] {
  for (let attempt = 0; attempt < 50; attempt++) {
    const route = [rng.int(0, side * side - 1)];
    const visited = new Set(route);
    while (route.length < length) {
      const cur = route[route.length - 1];
      const r = Math.floor(cur / side);
      const c = cur % side;
      const next = [
        [r - 1, c],
        [r + 1, c],
        [r, c - 1],
        [r, c + 1],
      ]
        .filter(([nr, nc]) => nr >= 0 && nr < side && nc >= 0 && nc < side)
        .map(([nr, nc]) => nr * side + nc)
        .filter((i) => !visited.has(i));
      if (next.length === 0) break;
      const chosen = rng.pick(next);
      route.push(chosen);
      visited.add(chosen);
    }
    if (route.length === length) return route;
  }
  throw new Error(`No se pudo generar una ruta de ${length} en ${side}x${side}`);
}

export function areAdjacent(a: number, b: number, side: number): boolean {
  const ra = Math.floor(a / side);
  const rb = Math.floor(b / side);
  return (ra === rb && Math.abs(a - b) === 1) || (a % side === b % side && Math.abs(ra - rb) === 1);
}

const pattern: Generator = ({ params: p, rng }) => {
  const side = spatialSide(p.itemCount);
  const cells = rng.sample(
    Array.from({ length: side * side }, (_, i) => i),
    Math.min(p.itemCount, side * side - 2),
  );
  return {
    instructions: `Memoriza las ${cells.length} casillas que se iluminan a la vez.`,
    recallPrompt: 'Toca las casillas que estaban iluminadas.',
    steps: singleStep({ type: 'grid', rows: side, cols: side, cells: highlightGrid(side, cells) }, simultaneousDuration(p, cells.length, 0.6, 900)),
    recall: { type: 'grid', rows: side, cols: side, ordered: false, expectedCells: cells },
  };
};

function orderedCells(side: number, cells: number[], p: { exposureMs: number; isiMs: number }): PresentationStep[] {
  return cells.map((cell) => ({
    display: { type: 'grid' as const, rows: side, cols: side, cells: highlightGrid(side, [cell]) },
    durationMs: p.exposureMs,
    gapMs: p.isiMs,
  }));
}

const sequence: Generator = ({ params: p, rng, reverse }) => {
  const side = spatialSide(p.itemCount);
  const all = Array.from({ length: side * side }, (_, i) => i);
  const cells = rng.sample(all, Math.min(p.itemCount, all.length));
  return {
    instructions: `Las casillas se iluminarán una a una (${cells.length} en total).`,
    recallPrompt: `Toca las casillas ${orderLabel(reverse)}.`,
    steps: orderedCells(side, cells, p),
    recall: { type: 'grid', rows: side, cols: side, ordered: true, expectedCells: inOrder(cells, reverse) },
  };
};

const route: Generator = ({ params: p, rng, reverse }) => {
  const length = Math.max(3, p.itemCount + 1);
  const side = Math.max(4, spatialSide(length));
  const path = randomRoute(rng, side, Math.min(length, side * side));
  return {
    instructions: `Sigue el recorrido de ${path.length} casillas: cada paso avanza a una casilla contigua.`,
    recallPrompt: `Repite la ruta ${orderLabel(reverse)}, casilla por casilla.`,
    steps: orderedCells(side, path, p),
    recall: { type: 'grid', rows: side, cols: side, ordered: true, expectedCells: inOrder(path, reverse) },
  };
};

const locations: Generator = (ctx) => {
  const items = pickPictograms(ctx.rng, poolFor(ctx), Math.min(ctx.params.itemCount, 10), ctx.params.distractorSimilarity).map(pictogramStimulus);
  const task = placementTask(ctx, items, true);
  return {
    instructions: `Cada elemento aparecerá en su casilla. Memoriza ${items.length} ubicaciones.`,
    recallPrompt: 'Elige cada elemento y colócalo donde apareció.',
    ...task,
  };
};

// --- Memoria mixta ---------------------------------------------------------------

type MixedKind = 'number' | 'color' | 'word' | 'image' | 'cell';
const MIXED_KINDS: MixedKind[] = ['number', 'color', 'word', 'image', 'cell'];
const MIX_SIDE = 3;
const MIX_IMAGES = pictogramsIn(['animals', 'objects', 'fruits', 'vehicles']);

function mixedItem(rng: Rng, kind: MixedKind, used: Set<string>): Stimulus {
  for (let guard = 0; guard < 30; guard++) {
    let s: Stimulus;
    switch (kind) {
      case 'number':
        s = numberStimulus(randomDigits(rng, 1)[0]);
        break;
      case 'color':
        s = colorStimulus(rng.pick(COLORS.filter((c) => c.s > 30)));
        break;
      case 'word':
        s = wordStimulus(pickWords(rng, 1, 'unrelated', 0.3)[0]);
        break;
      case 'image':
        s = pictogramStimulus(rng.pick(MIX_IMAGES));
        break;
      case 'cell':
        s = cellStimulus(rng.int(0, MIX_SIDE * MIX_SIDE - 1));
        break;
    }
    if (!used.has(s.key)) {
      used.add(s.key);
      return s;
    }
  }
  throw new Error('No se pudo generar un elemento mixto único');
}

function mixedOptions(rng: Rng, target: Stimulus, similarity: number): Stimulus[] {
  const used = new Set([target.key]);
  const wrong: Stimulus[] = [];
  if (target.kind === 'word') {
    for (const w of pickWordDistractors(rng, [target.text], 3, similarity)) wrong.push(wordStimulus(w));
  } else if (target.kind === 'color') {
    for (const c of pickColors(rng, 6, similarity).map(colorStimulus)) {
      if (!used.has(c.key) && wrong.length < 3) {
        used.add(c.key);
        wrong.push(c);
      }
    }
  }
  while (wrong.length < 3) {
    wrong.push(mixedItem(rng, target.kind as MixedKind, used));
  }
  return rng.shuffle([target, ...wrong]);
}

function mixedDisplayStep(s: Stimulus): PresentationStep['display'] {
  if (s.kind === 'cell') return { type: 'grid', rows: MIX_SIDE, cols: MIX_SIDE, cells: highlightGrid(MIX_SIDE, [s.index]) };
  return { type: 'single', stimulus: s };
}

const KIND_NAMES: Record<string, string> = { number: 'número', color: 'color', word: 'palabra', image: 'imagen', cell: 'posición' };

const mixedSequence: Generator = ({ params: p, rng, reverse }) => {
  const used = new Set<string>();
  // Reparto equilibrado de tipos, en orden aleatorio.
  const kinds = rng.shuffle(Array.from({ length: p.itemCount }, (_, i) => MIXED_KINDS[i % MIXED_KINDS.length]));
  const items = kinds.map((k) => mixedItem(rng, k, used));
  const order = inOrder(
    items.map((s, i) => ({ s, i })),
    reverse,
  );
  const questions: Question[] = order.map(({ s }, qi) => ({
    prompt: reverse
      ? `Elemento ${qi + 1} empezando por el final (${KIND_NAMES[s.kind]})`
      : `Elemento ${qi + 1} de ${items.length} (${KIND_NAMES[s.kind]})`,
    options: mixedOptions(rng, s, p.distractorSimilarity),
    answerKey: s.key,
  }));
  return {
    instructions: `Memoriza ${items.length} elementos de distinto tipo: números, colores, palabras, imágenes y posiciones.`,
    recallPrompt: `Identifica cada elemento ${orderLabel(reverse)}.`,
    steps: items.map((s) => ({ display: mixedDisplayStep(s), durationMs: p.exposureMs, gapMs: p.isiMs })),
    recall: { type: 'questions', questions },
  };
};

const mixedLocations: Generator = (ctx) => {
  const { params: p, rng } = ctx;
  const used = new Set<string>();
  const kinds: MixedKind[] = ['number', 'color', 'word', 'image'];
  const count = Math.min(10, Math.max(3, p.itemCount));
  const items = Array.from({ length: count }, (_, i) => mixedItem(rng, kinds[i % kinds.length], used));
  const task = placementTask(ctx, rng.shuffle(items), false);
  return {
    instructions: `Memoriza dónde está cada uno de los ${count} elementos de distinto tipo.`,
    recallPrompt: 'Elige cada elemento y colócalo en su casilla.',
    ...task,
  };
};

export const spatialGenerators: Partial<Record<ExerciseTypeId, Generator>> = {
  'sp-pattern': pattern,
  'sp-sequence': sequence,
  'sp-route': route,
  'sp-locations': locations,
  'mix-sequence': mixedSequence,
  'mix-locations': mixedLocations,
};
