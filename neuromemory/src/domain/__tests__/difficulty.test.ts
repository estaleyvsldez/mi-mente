import { applyResult, DEFAULT_RULES, initialProgress, type CategoryProgress, type RecentResult } from '../difficulty/adaptive';
import { CATEGORY_IDS } from '../core/types';
import { MAX_LEVEL, paramsForLevel, sanitizeParams } from '../difficulty/levels';

const result = (level: number, accuracy: number, extra: Partial<RecentResult> = {}): RecentResult => ({
  level,
  accuracy,
  responseTimeMs: 5000,
  responseLimitMs: 30000,
  itemCount: 5,
  timedOut: false,
  at: Date.now(),
  ...extra,
});

function play(progress: CategoryProgress, accs: number[], autoSpeed = false, extra: Partial<RecentResult> = {}) {
  let p = progress;
  let last;
  for (const a of accs) {
    last = applyResult(p, result(p.level, a, extra), { autoSpeed });
    p = last.progress;
  }
  return { progress: p, decision: last! };
}

describe('curvas de nivel', () => {
  it.each(CATEGORY_IDS)('%s: la dificultad crece de forma monótona', (category) => {
    let prev = paramsForLevel(category, 1);
    for (let level = 2; level <= MAX_LEVEL; level++) {
      const cur = paramsForLevel(category, level);
      expect(cur.itemCount).toBeGreaterThanOrEqual(prev.itemCount);
      expect(cur.exposureMs).toBeLessThanOrEqual(prev.exposureMs);
      expect(cur.distractorSimilarity).toBeGreaterThanOrEqual(prev.distractorSimilarity);
      expect(cur.retentionDelayMs).toBeGreaterThanOrEqual(prev.retentionDelayMs);
      prev = cur;
    }
  });

  it('el nivel 1 de números empieza con 3 elementos a 2 s', () => {
    const p = paramsForLevel('numbers', 1);
    expect(p.itemCount).toBe(3);
    expect(p.exposureMs).toBe(2000);
  });

  it('el factor de velocidad modifica la exposición', () => {
    expect(paramsForLevel('numbers', 1, 0.5).exposureMs).toBe(1000);
  });

  it('sanitiza parámetros inválidos', () => {
    const p = sanitizeParams({
      level: 99,
      itemCount: -3,
      exposureMs: 5,
      isiMs: NaN,
      responseTimeLimitMs: 10,
      retentionDelayMs: -1,
      distractorSimilarity: 4,
      simultaneous: 0,
      complexity: -1,
    });
    expect(p.level).toBe(MAX_LEVEL);
    expect(p.itemCount).toBe(1);
    expect(p.exposureMs).toBe(150);
    expect(p.isiMs).toBe(250);
    expect(p.responseTimeLimitMs).toBe(3000);
    expect(p.retentionDelayMs).toBe(0);
    expect(p.distractorSimilarity).toBe(1);
    expect(p.simultaneous).toBe(1);
    expect(p.complexity).toBe(0);
  });
});

describe('motor adaptativo', () => {
  it('no sube de nivel por completar una sola ronda perfecta', () => {
    const { decision } = play(initialProgress('numbers'), [1]);
    expect(decision.action).toBe('hold');
    expect(decision.reasons[0]).toMatch(/Faltan 2 rondas/);
  });

  it('sube tras 3 rondas precisas y consistentes', () => {
    const { decision, progress } = play(initialProgress('numbers'), [0.9, 1, 0.95]);
    expect(decision.action).toBe('promote');
    expect(progress.level).toBe(2);
    expect(progress.maxLevel).toBe(2);
  });

  it('no sube si el rendimiento es irregular', () => {
    const { decision } = play(initialProgress('numbers'), [1, 0.72, 1]);
    expect(decision.action).toBe('hold');
    expect(decision.reasons.join(' ')).toMatch(/irregular/);
  });

  it('no confunde velocidad con precisión: respuestas lentas frenan el ascenso', () => {
    const { decision } = play(initialProgress('numbers'), [1, 1, 1], false, { responseTimeMs: 29000 });
    expect(decision.action).toBe('hold');
    expect(decision.reasons.join(' ')).toMatch(/lentas/);
  });

  it('respuestas lentas sin límite de tiempo también se detectan', () => {
    const { decision } = play(initialProgress('numbers'), [1, 1, 1], false, { responseLimitMs: null, responseTimeMs: 60000, itemCount: 5 });
    expect(decision.action).toBe('hold');
  });

  it('baja tras dos rondas flojas', () => {
    const start = { ...initialProgress('colors'), level: 5, maxLevel: 5 };
    const { decision, progress } = play(start, [0.5, 0.5]);
    expect(decision.action).toBe('demote');
    expect(progress.level).toBe(4);
    expect(progress.maxLevel).toBe(5);
  });

  it('baja inmediatamente ante una ronda muy mala', () => {
    const start = { ...initialProgress('colors'), level: 5, maxLevel: 5 };
    expect(play(start, [0.1]).decision.action).toBe('demote');
  });

  it('nunca baja del nivel 1 ni sube del máximo', () => {
    expect(play(initialProgress('words'), [0, 0, 0]).progress.level).toBe(1);
    const top = { ...initialProgress('words'), level: MAX_LEVEL, maxLevel: MAX_LEVEL };
    const r = play(top, [1, 1, 1]);
    expect(r.progress.level).toBe(MAX_LEVEL);
    expect(r.decision.reasons.join(' ')).toMatch(/máximo/);
  });

  it('las categorías progresan de forma independiente', () => {
    const numbers = play(initialProgress('numbers'), [1, 1, 1]).progress;
    const images = play(initialProgress('images'), [0.4, 0.5, 0.4]).progress;
    expect(numbers.level).toBe(2);
    expect(images.level).toBe(1);
  });

  it('las rondas de otro nivel no cuentan para el ascenso', () => {
    let p = { ...initialProgress('numbers'), level: 3, maxLevel: 3 };
    p = applyResult(p, result(2, 1), { autoSpeed: false }).progress;
    p = applyResult(p, result(3, 1), { autoSpeed: false }).progress;
    const d = applyResult(p, result(3, 1), { autoSpeed: false });
    expect(d.action).toBe('hold');
  });

  it('velocidad automática: acelera con aciertos, ralentiza con fallos y se reinicia al cambiar de nivel', () => {
    let p = initialProgress('numbers');
    let d = applyResult(p, result(1, 1), { autoSpeed: true });
    expect(d.nextSpeedFactor).toBeCloseTo(DEFAULT_RULES.speedStepDown);
    expect(d.speedReason).toMatch(/más corta/);
    p = d.progress;
    d = applyResult(p, result(1, 0.5), { autoSpeed: true });
    expect(d.nextSpeedFactor).toBeGreaterThan(p.speedFactor);
    // forzar ascenso
    p = { ...initialProgress('numbers'), speedFactor: 0.8 };
    const up = play(p, [1, 1, 1], true);
    expect(up.decision.action).toBe('promote');
    expect(up.progress.speedFactor).toBe(1);
  });

  it('sin velocidad automática el factor no cambia', () => {
    const d = applyResult(initialProgress('numbers'), result(1, 1), { autoSpeed: false });
    expect(d.nextSpeedFactor).toBe(1);
    expect(d.speedReason).toBeNull();
  });

  it('guarda un historial acotado', () => {
    const { progress } = play(initialProgress('numbers'), Array(30).fill(0.7));
    expect(progress.recent.length).toBe(DEFAULT_RULES.historySize);
  });
});
