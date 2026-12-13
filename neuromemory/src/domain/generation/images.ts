import type { Rng } from '../core/rng';
import type { ExerciseTypeId, GridCellDisplay, PictogramGroup, PresentationStep, Question, Stimulus } from '../core/types';
import { colorStimulus, pickColors } from '../content/colors';
import { pickPictogramDistractors, pickPictograms, pictogramStimulus, pictogramsIn, PICTOGRAM_GROUP_LABELS, type PictogramDef } from '../content/pictograms';
import { type GeneratorContext, type Generator, gridSideFor, inOrder, orderLabel, sequentialSteps, simultaneousDuration, singleStep } from './shared';
import { EXERCISE_TYPES } from '../catalog';

function poolFor(ctx: GeneratorContext): PictogramDef[] {
  const groups = ctx.spec.options.pictogramGroups.length
    ? ctx.spec.options.pictogramGroups
    : (EXERCISE_TYPES[ctx.spec.typeId].defaultPictograms ?? ['animals']);
  return pictogramsIn(groups);
}

function targetsFor(ctx: GeneratorContext, pool: PictogramDef[], count: number): PictogramDef[] {
  return pickPictograms(ctx.rng, pool, Math.min(count, pool.length), ctx.params.distractorSimilarity);
}

function presentation(ctx: GeneratorContext, stimuli: Stimulus[]): PresentationStep[] {
  if (ctx.spec.options.presentationOrder === 'simultaneous') {
    const side = gridSideFor(stimuli.length, 1);
    const cols = Math.min(side, 4);
    const rows = Math.ceil(stimuli.length / cols);
    return singleStep(
      { type: 'grid', rows, cols, cells: Array.from({ length: rows * cols }, (_, index) => ({ index, stimulus: stimuli[index] })) },
      simultaneousDuration(ctx.params, stimuli.length),
    );
  }
  return sequentialSteps(stimuli, ctx.params);
}

/** Selección de lo visto entre distractores. */
function recallSet(ctx: GeneratorContext, prompt: string): ReturnType<Generator> {
  const pool = poolFor(ctx);
  const targets = targetsFor(ctx, pool, ctx.params.itemCount);
  const distractors = pickPictogramDistractors(ctx.rng, pool, targets, targets.length, ctx.params.distractorSimilarity);
  const stimuli = targets.map(pictogramStimulus);
  return {
    instructions: `Memoriza ${targets.length} imágenes.`,
    recallPrompt: prompt,
    steps: presentation(ctx, stimuli),
    recall: {
      type: 'set-select',
      options: ctx.rng.shuffle([...targets, ...distractors]).map(pictogramStimulus),
      expectedKeys: stimuli.map((s) => s.key),
      prompt: 'Imágenes vistas',
    },
  };
}

/** Flujo con repeticiones: devuelve la secuencia y los índices que son repetición. */
export function buildRepeatStream(rng: Rng, base: readonly Stimulus[], repeats: number, maxLag: number) {
  const stream: Stimulus[] = base.slice();
  const repeatSteps: number[] = [];
  for (let r = 0; r < repeats; r++) {
    // Inserta una repetición de un elemento ya mostrado, con un desfase de 1..maxLag.
    const insertAt = rng.int(2, stream.length);
    const lag = rng.int(1, Math.min(maxLag, insertAt));
    const source = stream[insertAt - lag];
    stream.splice(insertAt, 0, source);
  }
  const seen = new Set<string>();
  stream.forEach((s, i) => {
    if (seen.has(s.key)) repeatSteps.push(i);
    seen.add(s.key);
  });
  return { stream, repeatSteps };
}

const repeat: Generator = (ctx) => {
  const { params: p, rng } = ctx;
  const pool = poolFor(ctx);
  const base = targetsFor(ctx, pool, Math.max(4, p.itemCount + 2)).map(pictogramStimulus);
  const repeats = Math.max(2, Math.round(p.itemCount / 2.5));
  const maxLag = 1 + Math.round(p.complexity * 4);
  const { stream, repeatSteps } = buildRepeatStream(rng, base, repeats, maxLag);
  return {
    instructions: 'Las imágenes pasarán una a una. Pulsa «Repetida» en cuanto veas una que ya había aparecido.',
    recallPrompt: '',
    steps: sequentialSteps(stream, p, Math.max(p.exposureMs, 700)),
    recall: { type: 'repeat-detect', repeatSteps },
    allowSecondary: false,
  };
};

function placementTask(ctx: GeneratorContext, items: Stimulus[], sequential: boolean) {
  const { params: p, rng } = ctx;
  const side = gridSideFor(items.length, sequential ? 2.2 : 1.7);
  const cellsCount = side * side;
  const cells = rng.sample(
    Array.from({ length: cellsCount }, (_, i) => i),
    items.length,
  );
  const expected: Record<number, string> = {};
  const display: GridCellDisplay[] = Array.from({ length: cellsCount }, (_, index) => ({ index }));
  cells.forEach((cell, i) => {
    expected[cell] = items[i].key;
    display[cell] = { index: cell, stimulus: items[i] };
  });
  const steps: PresentationStep[] = sequential
    ? cells.map((cell, i) => ({
        display: {
          type: 'grid' as const,
          rows: side,
          cols: side,
          cells: Array.from({ length: cellsCount }, (_, index) => (index === cell ? { index, stimulus: items[i] } : { index })),
        },
        durationMs: p.exposureMs,
        gapMs: p.isiMs,
      }))
    : singleStep({ type: 'grid', rows: side, cols: side, cells: display }, simultaneousDuration(p, items.length, 0.8, 1500));
  return {
    steps,
    recall: { type: 'grid-place' as const, rows: side, cols: side, palette: rng.shuffle(items), expected },
  };
}

const position: Generator = (ctx) => {
  const items = targetsFor(ctx, poolFor(ctx), Math.min(ctx.params.itemCount, 12)).map(pictogramStimulus);
  const task = placementTask(ctx, items, false);
  return {
    instructions: `Memoriza dónde está cada una de las ${items.length} imágenes.`,
    recallPrompt: 'Elige una imagen y toca la casilla donde estaba.',
    ...task,
  };
};

function orderTask(ctx: GeneratorContext, pool: PictogramDef[]): ReturnType<Generator> {
  const { params: p, rng, reverse } = ctx;
  const targets = targetsFor(ctx, pool, p.itemCount);
  const extra = p.distractorSimilarity > 0.5 ? Math.round((p.distractorSimilarity - 0.5) * 6) : 0;
  const distractors = pickPictogramDistractors(rng, pool, targets, extra, p.distractorSimilarity);
  return {
    instructions: `Memoriza el orden de ${targets.length} imágenes.`,
    recallPrompt: `Toca las imágenes ${orderLabel(reverse)}.`,
    steps: sequentialSteps(targets.map(pictogramStimulus), p),
    recall: {
      type: 'ordered-pick',
      options: rng.shuffle([...targets, ...distractors]).map(pictogramStimulus),
      expectedKeys: inOrder(targets, reverse).map((t) => pictogramStimulus(t).key),
      allowRepeats: false,
    },
  };
}

const recognition: Generator = (ctx) => {
  const { params: p, rng } = ctx;
  const pool = poolFor(ctx);
  const targets = targetsFor(ctx, pool, p.itemCount);
  const distractors = pickPictogramDistractors(rng, pool, targets, targets.length, Math.max(0.5, p.distractorSimilarity));
  const probes = rng.shuffle([
    ...targets.map((t) => ({ stimulus: pictogramStimulus(t), wasShown: true })),
    ...distractors.map((d) => ({ stimulus: pictogramStimulus(d), wasShown: false })),
  ]);
  return {
    instructions: `Memoriza ${targets.length} imágenes. Luego decidirás, una a una, si las viste.`,
    recallPrompt: '¿Viste esta imagen?',
    steps: presentation(ctx, targets.map(pictogramStimulus)),
    recall: { type: 'probes', probes },
  };
};

// --- Animales y objetos ---------------------------------------------------------

const association: Generator = (ctx) => {
  const { params: p, rng } = ctx;
  const pool = poolFor(ctx);
  const pairCount = Math.max(2, Math.min(8, Math.round(p.itemCount * 0.7)));
  const groups = [...new Set(pool.map((x) => x.group))];
  let left: PictogramDef[];
  let right: PictogramDef[];
  if (groups.length >= 2) {
    const [g1, g2] = rng.sample(groups, 2);
    left = pickPictograms(
      rng,
      pool.filter((x) => x.group === g1),
      pairCount,
      p.distractorSimilarity,
    );
    right = pickPictograms(
      rng,
      pool.filter((x) => x.group === g2),
      pairCount,
      p.distractorSimilarity,
    );
  } else {
    const all = pickPictograms(rng, pool, pairCount * 2, p.distractorSimilarity);
    left = all.slice(0, pairCount);
    right = all.slice(pairCount);
  }
  const pairs = left.map((l, i) => [l, right[i]] as const);
  const steps = pairs.map(([a, b]) => ({
    display: { type: 'row' as const, stimuli: [pictogramStimulus(a), pictogramStimulus(b)] },
    durationMs: Math.round(p.exposureMs * 1.5),
    gapMs: p.isiMs,
  }));
  const questions: Question[] = rng.shuffle(pairs).map(([a, b]) => {
    const others = right.filter((r) => r.id !== b.id);
    const wrong = rng.sample(others, Math.min(3, others.length));
    return {
      prompt: '¿Con qué iba emparejado?',
      cue: pictogramStimulus(a),
      options: rng.shuffle([b, ...wrong]).map(pictogramStimulus),
      answerKey: pictogramStimulus(b).key,
    };
  });
  return {
    instructions: `Verás ${pairCount} parejas. Recuerda qué elementos iban juntos.`,
    recallPrompt: 'Elige la pareja de cada elemento.',
    steps,
    recall: { type: 'questions', questions },
  };
};

const classify: Generator = (ctx) => {
  const { params: p, rng } = ctx;
  const pool = poolFor(ctx);
  const groups = [...new Set(pool.map((x) => x.group))];
  const classOf = (x: PictogramDef) => (groups.length >= 2 ? x.group : x.family);
  const classes = [...new Set(pool.map(classOf))];
  const chosenClasses = rng.sample(classes, Math.min(classes.length, 2));
  const classPool = pool.filter((x) => chosenClasses.includes(classOf(x)));
  const shown = pickPictograms(rng, classPool, Math.min(Math.max(4, p.itemCount), classPool.length), 0.2);
  const targetClass = chosenClasses[0];
  const distractors = pickPictogramDistractors(rng, classPool, shown, Math.max(2, Math.round(shown.length * 0.6)), 0.3);
  const label = groups.length >= 2 ? PICTOGRAM_GROUP_LABELS[targetClass as PictogramGroup] : `de la familia «${familyLabel(targetClass)}»`;
  const expected = shown.filter((x) => classOf(x) === targetClass);
  return {
    instructions: `Memoriza ${shown.length} elementos. Después tendrás que clasificarlos.`,
    recallPrompt: `Selecciona solo los ${label.toLowerCase()} que viste.`,
    steps: sequentialSteps(shown.map(pictogramStimulus), p),
    recall: {
      type: 'set-select',
      options: rng.shuffle([...shown, ...distractors]).map(pictogramStimulus),
      expectedKeys: expected.map((x) => pictogramStimulus(x).key),
      prompt: `Solo ${label.toLowerCase()} vistos`,
    },
  };
};

const FAMILY_LABELS: Record<string, string> = {
  domestic: 'domésticos',
  farm: 'granja',
  wild: 'salvajes',
  bird: 'aves',
  sea: 'mar',
  reptile: 'reptiles y anfibios',
  insect: 'pequeños',
  tool: 'herramientas',
  home: 'hogar',
  office: 'oficina',
  tech: 'tecnología',
  music: 'música',
  sport: 'juego',
  clothes: 'vestir',
  kitchen: 'cocina',
};
function familyLabel(f: string): string {
  return FAMILY_LABELS[f] ?? f;
}

const features: Generator = (ctx) => {
  const { params: p, rng } = ctx;
  const pool = poolFor(ctx);
  const items = targetsFor(ctx, pool, Math.min(8, Math.max(3, p.itemCount)));
  const paletteSize = Math.min(6, Math.max(3, 3 + Math.round(p.complexity * 3)));
  const palette = pickColors(rng, paletteSize, p.distractorSimilarity * 0.6);
  const cards = items.map((item) => {
    const tint = colorStimulus(rng.pick(palette));
    const s = pictogramStimulus(item);
    return { item: s, tint, stimulus: { kind: 'card' as const, key: `card:${s.key}:${tint.key}`, item: s, tint } };
  });
  const questions: Question[] = rng.shuffle(cards).map(({ item, tint }) => {
    const others = palette.map(colorStimulus).filter((c) => c.key !== tint.key);
    return {
      prompt: '¿De qué color era su tarjeta?',
      cue: item,
      options: rng.shuffle([tint, ...rng.sample(others, Math.min(3, others.length))]),
      answerKey: tint.key,
    };
  });
  return {
    instructions: `Cada elemento aparece sobre una tarjeta de color. Recuerda el color de cada uno.`,
    recallPrompt: 'Elige el color de la tarjeta de cada elemento.',
    steps: sequentialSteps(
      cards.map((c) => c.stimulus),
      p,
      Math.round(p.exposureMs * 1.2),
    ),
    recall: { type: 'questions', questions },
  };
};

export const imageGenerators: Partial<Record<ExerciseTypeId, Generator>> = {
  'img-recall': (ctx) => recallSet(ctx, 'Selecciona todas las imágenes que viste.'),
  'img-repeat': repeat,
  'img-position': position,
  'img-order': (ctx) => orderTask(ctx, poolFor(ctx)),
  'img-recognition': recognition,
  'ao-recognition': (ctx) => {
    const forced = { ...ctx, params: { ...ctx.params, distractorSimilarity: Math.max(0.6, ctx.params.distractorSimilarity) } };
    const parts = recallSet(
      { ...forced, spec: { ...ctx.spec, options: { ...ctx.spec.options, presentationOrder: 'simultaneous' } } },
      'Selecciona los que viste. Los demás se parecen.',
    );
    return parts;
  },
  'ao-association': association,
  'ao-sequence': (ctx) => orderTask(ctx, poolFor(ctx)),
  'ao-classify': classify,
  'ao-features': features,
};

export { placementTask, poolFor };
