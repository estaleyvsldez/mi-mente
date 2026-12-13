import type { Exercise, Stimulus } from '../../domain/core/types';

/** Índice clave → estímulo de todo lo que aparece en un ejercicio. */
export function stimulusIndex(ex: Exercise): Map<string, Stimulus> {
  const map = new Map<string, Stimulus>();
  const add = (s?: Stimulus) => {
    if (!s) return;
    if (!map.has(s.key)) map.set(s.key, s);
    if (s.kind === 'pair') {
      add(s.a);
      add(s.b);
    }
    if (s.kind === 'card') {
      add(s.item);
      add(s.tint);
    }
  };
  for (const step of ex.steps) {
    const d = step.display;
    if (d.type === 'single') add(d.stimulus);
    if (d.type === 'row') d.stimuli.forEach(add);
    if (d.type === 'grid') d.cells.forEach((c) => add(c.stimulus));
  }
  const r = ex.recall;
  if (r.type === 'ordered-pick' || r.type === 'set-select') r.options.forEach(add);
  if (r.type === 'grid-place') r.palette.forEach(add);
  if (r.type === 'probes') r.probes.forEach((p) => add(p.stimulus));
  if (r.type === 'questions')
    r.questions.forEach((q) => {
      add(q.cue);
      q.options.forEach(add);
    });
  return map;
}

/** Duración total de la presentación incluyendo tareas secundarias. */
export function totalPresentationMs(ex: Exercise): number {
  return ex.steps.reduce((a, s) => a + s.durationMs + s.gapMs + (s.secondary?.windowMs ?? 0), 0) + ex.spec.params.retentionDelayMs;
}
