import {
  evaluateAnswers,
  evaluateFreeWords,
  evaluateKeypad,
  evaluatePlacement,
  evaluateSecondary,
  evaluateSequence,
  evaluateSet,
  scoreRound,
} from '../evaluation/evaluate';
import { paramsForLevel } from '../difficulty/levels';
import type { PresentationStep } from '../core/types';

describe('evaluación de secuencias', () => {
  it('detecta aciertos, posiciones equivocadas, olvidos e intrusiones', () => {
    // Esperado 7 3 9 2 5 1 — respuesta: 7 3 2 9 5 (intercambio 9↔2, falta el 1)
    const r = evaluateSequence(['7', '3', '9', '2', '5', '1'], ['7', '3', '2', '9', '5']);
    expect(r.correct).toBe(3);
    expect(r.misplaced).toBe(2);
    expect(r.omitted).toBe(1);
    expect(r.intrusions).toBe(0);
    expect(r.errors).toBe(3);
    expect(r.accuracy).toBeCloseTo((3 + 1) / 6);
    expect(r.items.map((i) => i.status)).toEqual(['correct', 'correct', 'misplaced', 'misplaced', 'correct', 'omitted']);
  });

  it('cuenta intrusiones y penaliza respuestas más largas', () => {
    const r = evaluateSequence(['1', '2', '3'], ['1', '2', '3', '8']);
    expect(r.correct).toBe(3);
    expect(r.intrusions).toBe(1);
    expect(r.accuracy).toBeCloseTo(3 / 4);
  });

  it('una sustitución cuenta como olvido + intrusión', () => {
    const r = evaluateSequence(['4', '5', '6'], ['4', '9', '6']);
    expect(r.correct).toBe(2);
    expect(r.omitted).toBe(1);
    expect(r.intrusions).toBe(1);
  });

  it('maneja elementos repetidos', () => {
    const r = evaluateSequence(['1', '1', '2'], ['1', '2', '1']);
    expect(r.correct).toBe(1);
    expect(r.misplaced).toBe(2);
    expect(r.omitted).toBe(0);
  });

  it('respuesta vacía = 0 %', () => {
    expect(evaluateSequence(['1', '2'], []).accuracy).toBe(0);
  });
});

describe('evaluación de conjuntos', () => {
  it('aciertos / (esperados + falsas alarmas)', () => {
    const r = evaluateSet(['a', 'b', 'c', 'd'], ['a', 'b', 'x']);
    expect(r.correct).toBe(2);
    expect(r.omitted).toBe(2);
    expect(r.intrusions).toBe(1);
    expect(r.accuracy).toBeCloseTo(2 / 5);
  });
  it('ignora duplicados', () => {
    expect(evaluateSet(['a'], ['a', 'a']).accuracy).toBe(1);
  });
  it('seleccionar todo no da la máxima puntuación', () => {
    expect(evaluateSet(['a', 'b'], ['a', 'b', 'c', 'd']).accuracy).toBeCloseTo(0.5);
  });
});

describe('recuerdo libre de palabras', () => {
  it('ignora mayúsculas y tildes y tolera una errata en palabras largas', () => {
    const r = evaluateFreeWords(['camión', 'biblioteca', 'sol'], ['CAMION', 'bibloteca', 'sal', 'luna']);
    expect(r.correct).toBe(2);
    expect(r.omitted).toBe(1);
    expect(r.intrusions).toBe(2);
  });
  it('no cuenta dos veces la misma palabra', () => {
    const r = evaluateFreeWords(['perro', 'gato'], ['perro', 'Perro']);
    expect(r.correct).toBe(1);
    expect(r.intrusions).toBe(0);
  });
});

describe('otras evaluaciones', () => {
  it('preguntas: correcto, incorrecto y sin responder', () => {
    const r = evaluateAnswers(['a', 'b', 'c'], ['a', 'x', null]);
    expect([r.correct, r.wrong, r.omitted]).toEqual([1, 1, 1]);
    expect(r.accuracy).toBeCloseTo(1 / 3);
  });

  it('colocación en cuadrícula', () => {
    const r = evaluatePlacement({ 0: 'A', 4: 'B', 8: 'C' }, { 0: 'A', 5: 'B', 8: 'X' });
    expect(r.correct).toBe(1);
    expect(r.misplaced).toBe(1); // B estaba en 4 y se colocó en 5
    expect(r.wrong).toBe(1); // en 8 iba C
    expect(r.intrusions).toBe(1); // celda 5 no tenía nada
  });

  it('varias secuencias numéricas ponderadas por longitud', () => {
    const r = evaluateKeypad(['1234', '56'], ['1234', '00'], false);
    expect(r.total).toBe(6);
    expect(r.accuracy).toBeCloseTo(4 / 6);
  });

  it('números de varias cifras separados por espacios', () => {
    const r = evaluateKeypad(['12 345 6'], ['12 345 7'], true);
    expect(r.correct).toBe(2);
    expect(r.total).toBe(3);
  });

  it('tarea secundaria', () => {
    const steps: PresentationStep[] = [
      { display: { type: 'text', text: '' }, durationMs: 1, gapMs: 0, secondary: { prompt: '', answer: true, windowMs: 1 } },
      { display: { type: 'text', text: '' }, durationMs: 1, gapMs: 0 },
      { display: { type: 'text', text: '' }, durationMs: 1, gapMs: 0, secondary: { prompt: '', answer: false, windowMs: 1 } },
    ];
    expect(evaluateSecondary(steps, [true, null])).toEqual({ total: 2, correct: 1, missed: 1, accuracy: 0.5 });
    expect(evaluateSecondary([steps[1]], [])).toBeNull();
  });
});

describe('puntuación', () => {
  it('crece con la precisión, la carga y la velocidad', () => {
    const easy = paramsForLevel('numbers', 1);
    const hard = paramsForLevel('numbers', 15);
    expect(scoreRound(easy, 1, null)).toBeGreaterThan(scoreRound(easy, 0.5, null));
    expect(scoreRound(hard, 1, null)).toBeGreaterThan(scoreRound(easy, 1, null));
    expect(scoreRound(easy, 0, null)).toBe(0);
    expect(scoreRound({ ...easy, exposureMs: 300 }, 1, null)).toBeGreaterThan(scoreRound(easy, 1, null));
  });
});
