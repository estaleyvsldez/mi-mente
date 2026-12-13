import { perfectResponse } from '../../../domain/evaluation/solution';
import { emptyResponse } from '../../../domain/evaluation/evaluate';
import { MODE_DEFAULTS, type SessionConfig } from '../../../domain/modes/planner';
import { migrate } from '../../../data/migrations';
import { Repository } from '../../../data/repository';
import { openNodeDatabase } from '../../../data/__tests__/nodeSqlite';
import { completeRound, finishSession, resumeSession, startSession, type SessionRuntime } from '../sessionEngine';

async function repo() {
  const db = openNodeDatabase();
  await migrate(db);
  return new Repository(db);
}

const base: SessionConfig = {
  mode: 'free',
  category: 'numbers',
  typeId: 'num-sequence',
  rounds: 4,
  difficulty: { kind: 'adaptive' },
  autoSpeed: false,
  exposureOverrideMs: null,
  options: {},
  seed: 42,
};

async function playRound(r: Repository, rt: SessionRuntime, perfect: boolean, now: number) {
  return completeRound(
    r,
    rt,
    {
      response: perfect ? perfectResponse(rt.exercise!) : emptyResponse(rt.exercise!),
      responseTimeMs: 3000,
      timedOut: false,
      secondaryAnswers: [],
      presentationMs: 8000,
      now,
    },
    [],
  );
}

describe('motor de sesión', () => {
  it('sesión libre completa: guarda rondas, sube de nivel y desbloquea logros', async () => {
    const r = await repo();
    let rt = await startSession(r, base, 1000);
    expect(rt.current?.spec.params.level).toBe(1);
    for (let i = 0; i < 4; i++) {
      const res = await playRound(r, rt, true, 2000 + i);
      expect(res.completed.evaluation.accuracy).toBe(1);
      rt = res.runtime;
    }
    expect(rt.current).toBeNull();
    // 3 rondas perfectas → nivel 2; la cuarta ya se jugó en nivel 2.
    expect(rt.records.map((x) => x.level)).toEqual([1, 1, 1, 2]);
    expect((await r.getProgress()).numbers?.level).toBe(2);

    const fin = await finishSession(r, rt, 9000);
    expect(fin.unlocked.map((a) => a.id)).toEqual(expect.arrayContaining(['first-round']));
    const stored = await r.getSession(rt.sessionId);
    expect(stored?.status).toBe('completed');
    expect(stored?.roundsCompleted).toBe(4);
    expect(stored?.summary?.unlockedAchievements).toContain('first-round');
    // Los logros no se repiten en la siguiente sesión.
    const rt2 = await startSession(r, base, 10000);
    const after = await playRound(r, rt2, true, 10001);
    const fin2 = await finishSession(r, { ...after.runtime, current: null }, 11000);
    expect(fin2.unlocked.map((a) => a.id)).not.toContain('first-round');
  });

  it('una sesión sin rondas no deja rastro', async () => {
    const r = await repo();
    const rt = await startSession(r, base);
    await finishSession(r, rt);
    expect(await r.getSession(rt.sessionId)).toBeNull();
  });

  it('recupera una sesión interrumpida en la ronda siguiente', async () => {
    const r = await repo();
    let rt = await startSession(r, base, 1000);
    rt = (await playRound(r, rt, true, 2000)).runtime;
    rt = (await playRound(r, rt, false, 3000)).runtime;
    const expectedNext = rt.exercise;
    // La app se cierra aquí. Al volver:
    const active = await r.getActiveSession();
    expect(active?.id).toBe(rt.sessionId);
    const resumed = await resumeSession(r, active!);
    expect(resumed.outcomes).toHaveLength(2);
    expect(JSON.stringify(resumed.exercise)).toBe(JSON.stringify(expectedNext));
  });

  it('las rondas con dificultad personalizada no alteran el nivel adaptativo', async () => {
    const r = await repo();
    let rt = await startSession(r, { ...base, difficulty: { kind: 'level', level: 9 } }, 1000);
    expect(rt.current?.adaptive).toBe(false);
    rt = await startSession(r, { ...base, exposureOverrideMs: 300 }, 1000);
    expect(rt.current?.adaptive).toBe(false);
    rt = (await playRound(r, rt, true, 2000)).runtime;
    expect((await r.getProgress()).numbers).toBeUndefined();
  });

  it('desafío diario completo queda registrado', async () => {
    const r = await repo();
    let rt = await startSession(r, { ...base, mode: 'daily', category: null, typeId: null, dateKey: '2026-12-13' }, 1000);
    let n = 0;
    while (rt.current) {
      rt = (await playRound(r, rt, true, 2000 + n++)).runtime;
    }
    expect(n).toBe(MODE_DEFAULTS.dailyRounds);
    await finishSession(r, rt, 5000);
    expect((await r.dailyHistory())[0]).toEqual(expect.objectContaining({ dateKey: '2026-12-13', accuracy: 1 }));
  });

  it('evaluación incompleta se marca como abandonada; completa calcula el índice', async () => {
    const r = await repo();
    let rt = await startSession(r, { ...base, mode: 'assessment', category: null, typeId: null }, 1000);
    rt = (await playRound(r, rt, true, 2000)).runtime;
    await finishSession(r, rt, 3000);
    expect((await r.getSession(rt.sessionId))?.status).toBe('abandoned');

    let full = await startSession(r, { ...base, mode: 'assessment', category: null, typeId: null, seed: 7 }, 4000);
    let i = 0;
    while (full.current) full = (await playRound(r, full, i++ % 2 === 0, 5000 + i)).runtime;
    const fin = await finishSession(r, full, 9000);
    expect(fin.summary.assessmentIndex).toBe(50);
    expect((await r.getProgress()).numbers).toBeUndefined();
  });

  it('el modo progresivo termina al perder las tres vidas', async () => {
    const r = await repo();
    let rt = await startSession(r, { ...base, mode: 'progressive' }, 1000);
    let n = 0;
    while (rt.current && n < 10) rt = (await playRound(r, rt, false, 2000 + n++)).runtime;
    expect(n).toBe(3);
  });
});
