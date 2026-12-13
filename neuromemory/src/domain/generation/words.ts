import type { ExerciseTypeId, Question } from '../core/types';
import { normalizeWord, pickWordDistractors, pickWords, wordStimulus } from '../content/words';
import { generateParagraph, pickPhrase, tokenizePhrase } from '../content/texts';
import { customWindow, type Generator, type GeneratorContext, inOrder, orderLabel, sequentialSteps, simultaneousDuration, singleStep } from './shared';

function wordList(ctx: GeneratorContext): string[] {
  const custom = ctx.spec.options.customItems;
  if (custom && custom.length) return customWindow(ctx.rng, custom, ctx.params.itemCount);
  return pickWords(ctx.rng, ctx.params.itemCount, ctx.spec.options.wordRelation, ctx.params.complexity);
}

const free: Generator = (ctx) => {
  const words = wordList(ctx);
  const stimuli = words.map(wordStimulus);
  const simultaneous = ctx.spec.options.presentationOrder === 'simultaneous';
  return {
    instructions: `Memoriza ${words.length} palabras.`,
    recallPrompt: 'Escribe todas las palabras que recuerdes, en cualquier orden.',
    steps: simultaneous ? singleStep({ type: 'row', stimuli }, simultaneousDuration(ctx.params, words.length, 0.9)) : sequentialSteps(stimuli, ctx.params),
    recall: { type: 'text-recall', expectedWords: words, ordered: false },
  };
};

const order: Generator = (ctx) => {
  const { params: p, rng, reverse } = ctx;
  const words = wordList(ctx);
  const extra = p.distractorSimilarity > 0.5 ? Math.round((p.distractorSimilarity - 0.5) * 6) : 0;
  const distractors = pickWordDistractors(rng, words, extra, p.distractorSimilarity);
  return {
    instructions: `Memoriza el orden de ${words.length} palabras.`,
    recallPrompt: `Toca las palabras ${orderLabel(reverse)}.`,
    steps: sequentialSteps(words.map(wordStimulus), p),
    recall: {
      type: 'ordered-pick',
      options: rng.shuffle([...words, ...distractors]).map(wordStimulus),
      expectedKeys: inOrder(words, reverse).map((w) => wordStimulus(w).key),
      allowRepeats: false,
    },
  };
};

export const BLANK = '＿＿＿';

const missing: Generator = (ctx) => {
  const { params: p, rng } = ctx;
  const words = wordList(ctx);
  const gapCount = Math.max(1, Math.min(words.length - 1, Math.round(words.length / 4)));
  const gaps = rng
    .sample(
      words.map((_, i) => i),
      gapCount,
    )
    .sort((a, b) => a - b);
  const questions: Question[] = gaps.map((gap, qi) => {
    const listText = words.map((w, i) => (i === gap ? '【 ? 】' : gaps.includes(i) ? BLANK : w)).join(' · ');
    const wrong = pickWordDistractors(rng, words, 3, Math.max(0.4, p.distractorSimilarity));
    return {
      prompt: `Hueco ${qi + 1} de ${gapCount}: ${listText}`,
      options: rng.shuffle([words[gap], ...wrong]).map(wordStimulus),
      answerKey: wordStimulus(words[gap]).key,
    };
  });
  return {
    instructions: `Memoriza la lista de ${words.length} palabras en orden. Después faltarán algunas.`,
    recallPrompt: 'Elige la palabra que falta en cada hueco.',
    steps: sequentialSteps(words.map(wordStimulus), p),
    recall: { type: 'questions', questions },
  };
};

// --- Frases y textos ------------------------------------------------------------

function phraseFor(ctx: GeneratorContext, extraWords = 2): string {
  const custom = ctx.spec.options.customItems;
  if (custom && custom.length) return ctx.rng.pick(custom);
  return pickPhrase(ctx.rng, ctx.params.itemCount + extraWords);
}

function readingMs(ctx: GeneratorContext, text: string): number {
  const words = tokenizePhrase(text).length;
  return Math.max(1500, Math.round((words * ctx.params.exposureMs + 800) / 10) * 10);
}

const phrase: Generator = (ctx) => {
  const { params: p, rng } = ctx;
  const text = phraseFor(ctx);
  const tokens = tokenizePhrase(text);
  const extra = p.distractorSimilarity > 0.5 ? Math.round((p.distractorSimilarity - 0.5) * 6) : 0;
  const distractors = pickWordDistractors(rng, tokens, extra, 0.5);
  return {
    instructions: 'Lee y memoriza la frase completa.',
    recallPrompt: 'Reconstruye la frase tocando las palabras en orden.',
    steps: singleStep({ type: 'text', text }, readingMs(ctx, text)),
    recall: {
      type: 'ordered-pick',
      options: rng.shuffle([...tokens, ...distractors]).map(wordStimulus),
      expectedKeys: tokens.map((t) => wordStimulus(t).key),
      allowRepeats: false,
    },
  };
};

const cloze: Generator = (ctx) => {
  const { params: p, rng } = ctx;
  const text = phraseFor(ctx, 4);
  const tokens = tokenizePhrase(text);
  const content = tokens.map((t, i) => ({ t, i })).filter(({ t }) => normalizeWord(t).length >= 4);
  const candidates = content.length ? content : tokens.map((t, i) => ({ t, i }));
  const blanks = rng.sample(candidates, Math.max(1, Math.min(candidates.length, Math.round(p.itemCount / 4)))).sort((a, b) => a.i - b.i);
  const blankIdx = new Set(blanks.map((b) => b.i));
  const questions: Question[] = blanks.map((b, qi) => {
    const shown = tokens.map((t, i) => (i === b.i ? '【 ? 】' : blankIdx.has(i) ? BLANK : t)).join(' ');
    // Distractores: otra palabra oculta de la misma frase (si hay varios huecos) y palabras del banco
    // que no aparecen en la frase. Nunca una palabra visible en el enunciado.
    const visible = new Set(tokens.filter((_, i) => !blankIdx.has(i)).map(normalizeWord));
    const hiddenOthers = blanks.filter((o) => o.i !== b.i && normalizeWord(o.t) !== normalizeWord(b.t) && !visible.has(normalizeWord(o.t))).map((o) => o.t);
    const bank = pickWordDistractors(rng, [b.t], 6, p.distractorSimilarity).filter((w) => !visible.has(normalizeWord(w)));
    const wrong = [...rng.sample(hiddenOthers, Math.min(1, hiddenOthers.length)), ...bank]
      .filter((w, i, arr) => arr.findIndex((x) => normalizeWord(x) === normalizeWord(w)) === i)
      .slice(0, 3);
    return {
      prompt: `Hueco ${qi + 1} de ${blanks.length}: ${shown}`,
      options: rng.shuffle([b.t, ...wrong]).map(wordStimulus),
      answerKey: wordStimulus(b.t).key,
    };
  });
  return {
    instructions: 'Lee y memoriza la frase. Después tendrás que completarla.',
    recallPrompt: 'Elige la palabra de cada hueco.',
    steps: singleStep({ type: 'text', text }, readingMs(ctx, text)),
    recall: { type: 'questions', questions },
  };
};

const paragraph: Generator = (ctx) => {
  const { params: p, rng } = ctx;
  const para = generateParagraph(rng, p.itemCount);
  const qCount = Math.min(para.facts.length, Math.max(3, Math.round(p.itemCount * 0.6)));
  const chosen = new Set(rng.sample(para.facts, qCount));
  const questions: Question[] = para.facts
    .filter((f) => chosen.has(f))
    .map((f) => ({
      prompt: f.question,
      options: rng.shuffle([f.value, ...rng.sample(f.alternatives, Math.min(3, f.alternatives.length))]).map(wordStimulus),
      answerKey: wordStimulus(f.value).key,
    }));
  return {
    instructions: 'Lee el párrafo con atención: después responderás preguntas sobre sus detalles.',
    recallPrompt: 'Responde a cada pregunta.',
    steps: singleStep({ type: 'text', text: para.text }, readingMs(ctx, para.text)),
    recall: { type: 'questions', questions },
    allowSecondary: false,
  };
};

const keywords: Generator = (ctx) => {
  const { rng } = ctx;
  const para = generateParagraph(rng, Math.max(6, ctx.params.itemCount));
  const keyFacts = para.facts.filter((f) => f.keyword);
  const targets = keyFacts.map((f) => f.value);
  const distractors = keyFacts.flatMap((f) => rng.sample(f.alternatives, 1));
  return {
    instructions: 'Lee el párrafo. Después tendrás que reconocer las palabras clave que aparecían.',
    recallPrompt: 'Selecciona las palabras que aparecían en el texto.',
    steps: singleStep({ type: 'text', text: para.text }, readingMs(ctx, para.text)),
    recall: {
      type: 'set-select',
      options: rng.shuffle([...targets, ...distractors]).map(wordStimulus),
      expectedKeys: targets.map((t) => wordStimulus(t).key),
      prompt: 'Palabras del texto',
    },
    allowSecondary: false,
  };
};

export const wordGenerators: Partial<Record<ExerciseTypeId, Generator>> = {
  'word-free': free,
  'word-order': order,
  'word-missing': missing,
  'text-phrase': phrase,
  'text-cloze': cloze,
  'text-paragraph': paragraph,
  'text-keywords': keywords,
};
