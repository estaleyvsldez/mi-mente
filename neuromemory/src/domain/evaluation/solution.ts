import type { Exercise, RecallResponse } from '../core/types';

/** Respuesta correcta de un ejercicio (para mostrar la solución y para pruebas). */
export function perfectResponse(ex: Exercise): RecallResponse {
  const t = ex.recall;
  switch (t.type) {
    case 'keypad':
      return { type: 'keypad', groups: t.expectedGroups };
    case 'ordered-pick':
      return { type: 'ordered-pick', keys: t.expectedKeys };
    case 'set-select':
      return { type: 'set-select', keys: t.expectedKeys };
    case 'grid':
      return { type: 'grid', cells: t.expectedCells };
    case 'grid-place':
      return { type: 'grid-place', placement: t.expected };
    case 'probes':
      return { type: 'probes', answers: t.probes.map((p) => p.wasShown) };
    case 'text-recall':
      return { type: 'text-recall', words: t.expectedWords };
    case 'questions':
      return { type: 'questions', answers: t.questions.map((q) => q.answerKey) };
    case 'repeat-detect':
      return { type: 'repeat-detect', tappedSteps: t.repeatSteps };
  }
}

