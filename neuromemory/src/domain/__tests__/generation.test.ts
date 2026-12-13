import { EXERCISE_TYPES } from '../catalog';
import { EXERCISE_TYPE_IDS, type Exercise, type ExerciseTypeId } from '../core/types';
import { perfectResponse } from '../evaluation/solution';
import { paramsForLevel } from '../difficulty/levels';
import { emptyResponse, evaluateRecall } from '../evaluation/evaluate';
import { generateExercise, withDefaultOptions } from '../generation';
import { buildRepeatStream } from '../generation/images';
import { areAdjacent, randomRoute } from '../generation/spatial';
import { createRng } from '../core/rng';
import { numberStimulus } from '../generation/shared';

function countKeys(keys: string[]): Map<string, number> {
  const m = new Map<string, number>();
  keys.forEach((k) => m.set(k, (m.get(k) ?? 0) + 1));
  return m;
}

function assertValid(ex: Exercise) {
  expect(ex.steps.length).toBeGreaterThan(0);
  for (const s of ex.steps) {
    expect(s.durationMs).toBeGreaterThan(0);
    expect(s.gapMs).toBeGreaterThanOrEqual(0);
  }
  const t = ex.recall;
  switch (t.type) {
    case 'keypad':
      expect(t.expectedGroups.length).toBe(t.prompts.length);
      t.expectedGroups.forEach((g) => expect(g.length).toBeGreaterThan(0));
      break;
    case 'ordered-pick': {
      const opts = countKeys(t.options.map((o) => o.key));
      const exp = countKeys(t.expectedKeys);
      for (const [k, n] of exp) {
        expect(opts.has(k)).toBe(true);
        if (!t.allowRepeats) expect(opts.get(k)!).toBeGreaterThanOrEqual(n);
      }
      break;
    }
    case 'set-select': {
      const keys = t.options.map((o) => o.key);
      expect(new Set(keys).size).toBe(keys.length);
      t.expectedKeys.forEach((k) => expect(keys).toContain(k));
      expect(keys.length).toBeGreaterThan(t.expectedKeys.length);
      break;
    }
    case 'grid':
      expect(new Set(t.expectedCells).size).toBe(t.expectedCells.length);
      t.expectedCells.forEach((c) => {
        expect(c).toBeGreaterThanOrEqual(0);
        expect(c).toBeLessThan(t.rows * t.cols);
      });
      break;
    case 'grid-place': {
      const palette = new Set(t.palette.map((p) => p.key));
      for (const [cell, key] of Object.entries(t.expected)) {
        expect(Number(cell)).toBeLessThan(t.rows * t.cols);
        expect(palette.has(key)).toBe(true);
      }
      break;
    }
    case 'probes':
      expect(t.probes.some((p) => p.wasShown)).toBe(true);
      expect(t.probes.some((p) => !p.wasShown)).toBe(true);
      expect(new Set(t.probes.map((p) => p.stimulus.key)).size).toBe(t.probes.length);
      break;
    case 'questions':
      expect(t.questions.length).toBeGreaterThan(0);
      for (const q of t.questions) {
        const keys = q.options.map((o) => o.key);
        expect(keys).toContain(q.answerKey);
        expect(new Set(keys).size).toBe(keys.length);
        expect(keys.length).toBeGreaterThanOrEqual(2);
      }
      break;
    case 'text-recall':
      expect(t.expectedWords.length).toBeGreaterThan(0);
      break;
    case 'repeat-detect': {
      expect(t.repeatSteps.length).toBeGreaterThan(0);
      const keys = ex.steps.map((s) => (s.display.type === 'single' ? s.display.stimulus.key : ''));
      for (const i of t.repeatSteps) expect(keys.slice(0, i)).toContain(keys[i]);
      break;
    }
  }
}

const LEVELS = [1, 6, 12, 20, 30];
const SEEDS = [1, 42, 9001];

describe('generación de ejercicios', () => {
  it('existe un generador para cada tipo del catálogo', () => {
    expect(Object.keys(EXERCISE_TYPES).sort()).toEqual([...EXERCISE_TYPE_IDS].sort());
  });

  describe.each(EXERCISE_TYPE_IDS.map((id) => [id]))('%s', (typeId: ExerciseTypeId) => {
    const info = EXERCISE_TYPES[typeId];
    it.each(LEVELS)('nivel %i: estructura válida, respuesta perfecta = 100 %, vacía = 0 %', (level) => {
      for (const seed of SEEDS) {
        for (const reverse of info.supportsReverse ? [false, true] : [false]) {
          for (const simultaneous of info.supportsSimultaneous ? [false, true] : [false]) {
            const ex = generateExercise({
              typeId,
              params: paramsForLevel(info.category, level),
              options: withDefaultOptions({
                recallOrder: reverse ? 'reverse' : 'forward',
                presentationOrder: simultaneous ? 'simultaneous' : 'sequential',
                pictogramGroups: info.defaultPictograms ?? [],
                wordRelation: seed % 2 ? 'related' : 'unrelated',
              }),
              seed,
            });
            expect(ex.category).toBe(info.category);
            assertValid(ex);
            expect(evaluateRecall(ex.recall, perfectResponse(ex)).accuracy).toBe(1);
            expect(evaluateRecall(ex.recall, emptyResponse(ex)).accuracy).toBe(0);
          }
        }
      }
    });

    it('es determinista para la misma semilla', () => {
      const spec = {
        typeId,
        params: paramsForLevel(info.category, 8),
        options: withDefaultOptions({ pictogramGroups: info.defaultPictograms ?? [] }),
        seed: 777,
      };
      expect(JSON.stringify(generateExercise(spec))).toBe(JSON.stringify(generateExercise(spec)));
    });

    if (info.supportsMultitask) {
      it('intercala tareas secundarias en modo multitarea', () => {
        const ex = generateExercise({
          typeId,
          params: paramsForLevel(info.category, 5),
          options: withDefaultOptions({ multitask: true, pictogramGroups: info.defaultPictograms ?? [] }),
          seed: 3,
        });
        expect(ex.steps.some((s) => s.secondary)).toBe(true);
      });
    }
  });

  it('la cantidad de elementos del nivel se respeta en secuencias numéricas', () => {
    for (const level of LEVELS) {
      const params = paramsForLevel('numbers', level);
      const ex = generateExercise({ typeId: 'num-sequence', params, options: withDefaultOptions(), seed: level });
      expect(ex.steps).toHaveLength(params.itemCount);
      expect(ex.recall.type === 'keypad' && ex.recall.expectedGroups[0].length).toBe(params.itemCount);
    }
  });

  it('el orden inverso invierte la respuesta esperada', () => {
    const params = paramsForLevel('numbers', 5);
    const fwd = generateExercise({ typeId: 'num-sequence', params, options: withDefaultOptions(), seed: 11 });
    const rev = generateExercise({ typeId: 'num-sequence', params, options: withDefaultOptions({ recallOrder: 'reverse' }), seed: 11 });
    if (fwd.recall.type !== 'keypad' || rev.recall.type !== 'keypad') throw new Error('tipo inesperado');
    expect(rev.recall.expectedGroups[0]).toBe(fwd.recall.expectedGroups[0].split('').reverse().join(''));
  });

  it('usa los elementos de una lista personalizada', () => {
    const items = ['314', '15', '9265', '35', '89', '79'];
    const ex = generateExercise({
      typeId: 'num-sequence',
      params: { ...paramsForLevel('numbers', 1), itemCount: 20 },
      options: withDefaultOptions({ customItems: items }),
      seed: 1,
    });
    if (ex.recall.type !== 'keypad') throw new Error('tipo inesperado');
    expect(ex.recall.tokenized).toBe(true);
    expect(ex.recall.expectedGroups[0]).toBe(items.join(' '));
    const windowed = generateExercise({
      typeId: 'num-sequence',
      params: { ...paramsForLevel('numbers', 1), itemCount: 3 },
      options: withDefaultOptions({ customItems: items }),
      seed: 5,
    });
    if (windowed.recall.type !== 'keypad') throw new Error('tipo inesperado');
    const tokens = windowed.recall.expectedGroups[0].split(' ');
    expect(tokens).toHaveLength(3);
    expect(items.join(',')).toContain(tokens.join(','));
  });

  it('las rutas espaciales avanzan por casillas contiguas sin repetir', () => {
    const rng = createRng(99);
    for (let n = 0; n < 50; n++) {
      const route = randomRoute(rng, 5, 9);
      expect(new Set(route).size).toBe(9);
      for (let i = 1; i < route.length; i++) expect(areAdjacent(route[i - 1], route[i], 5)).toBe(true);
    }
  });

  it('el flujo de repetidas marca exactamente las repeticiones', () => {
    const rng = createRng(5);
    const base = ['1', '2', '3', '4', '5'].map(numberStimulus);
    const { stream, repeatSteps } = buildRepeatStream(rng, base, 3, 2);
    expect(stream).toHaveLength(8);
    expect(repeatSteps).toHaveLength(3);
  });

  it('completar frases: ninguna opción incorrecta es una palabra visible en el enunciado', () => {
    for (const level of [1, 10, 20, 30]) {
      for (let seed = 1; seed <= 40; seed++) {
        const ex = generateExercise({ typeId: 'text-cloze', params: paramsForLevel('texts', level), options: withDefaultOptions(), seed });
        if (ex.recall.type !== 'questions') throw new Error('tipo de tarea inesperado');
        for (const q of ex.recall.questions) {
          const visible = new Set(
            q.prompt
              .split(':')
              .slice(1)
              .join(':')
              .toLowerCase()
              .split(/[\s.,;:¡!¿?]+/),
          );
          for (const o of q.options) {
            if (o.key === q.answerKey || o.kind !== 'word') continue;
            expect(visible.has(o.text.toLowerCase())).toBe(false);
          }
          expect(new Set(q.options.map((o) => o.key)).size).toBe(q.options.length);
        }
      }
    }
  });
});
