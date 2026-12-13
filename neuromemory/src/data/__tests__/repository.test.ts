import fs from 'fs';
import os from 'os';
import path from 'path';
import { applyResult, initialProgress } from '../../domain/difficulty/adaptive';
import { paramsForLevel } from '../../domain/difficulty/levels';
import { evaluateRecall } from '../../domain/evaluation/evaluate';
import { generateExercise, withDefaultOptions } from '../../domain/generation';
import type { SessionConfig } from '../../domain/modes/planner';
import type { RoundRecord } from '../../domain/stats/records';
import { migrate, SCHEMA_VERSION } from '../migrations';
import { Repository, ValidationError } from '../repository';
import { openNodeDatabase } from './nodeSqlite';

const config: SessionConfig = {
  mode: 'free',
  category: 'numbers',
  typeId: 'num-sequence',
  rounds: 3,
  difficulty: { kind: 'adaptive' },
  autoSpeed: true,
  exposureOverrideMs: null,
  options: {},
  seed: 1,
};

function makeRound(sessionId: string, index: number, accuracy: number, createdAt = Date.now()) {
  const exercise = generateExercise({ typeId: 'num-sequence', params: paramsForLevel('numbers', 1), options: withDefaultOptions(), seed: index });
  const response = { type: 'keypad' as const, groups: ['123'] };
  const evaluation = evaluateRecall(exercise.recall, response);
  const record: RoundRecord = {
    id: `r-${sessionId}-${index}`,
    sessionId,
    index,
    createdAt,
    mode: 'free',
    category: 'numbers',
    typeId: 'num-sequence',
    level: 1,
    itemCount: 3,
    exposureMs: 2000,
    responseTimeMs: 4200,
    responseLimitMs: 30000,
    timedOut: false,
    accuracy,
    correct: evaluation.correct,
    errors: evaluation.errors,
    misplaced: evaluation.misplaced,
    omitted: evaluation.omitted,
    intrusions: evaluation.intrusions,
    total: evaluation.total,
    score: Math.round(accuracy * 40),
    secondaryAccuracy: null,
    durationMs: 15000,
    adaptive: true,
  };
  return { record, exercise, response, evaluation, decision: null };
}

async function setup(file?: string) {
  const db = openNodeDatabase(file);
  await migrate(db);
  return { db, repo: new Repository(db) };
}

describe('migraciones', () => {
  it('crean el esquema y son idempotentes', async () => {
    const { db } = await setup();
    expect(await migrate(db)).toBe(SCHEMA_VERSION);
    const v = await db.getFirstAsync<{ user_version: number }>('PRAGMA user_version', []);
    expect(v?.user_version).toBe(SCHEMA_VERSION);
    db.close();
  });
});

describe('repositorio', () => {
  it('ciclo de sesión: rondas, totales, progreso y cierre', async () => {
    const { db, repo } = await setup();
    const sid = await repo.createSession(config, 1000);
    expect((await repo.getActiveSession())?.id).toBe(sid);

    const p1 = applyResult(
      initialProgress('numbers'),
      { level: 1, accuracy: 1, responseTimeMs: 4000, responseLimitMs: 30000, itemCount: 3, timedOut: false, at: 2000 },
      { autoSpeed: true },
    ).progress;
    await repo.saveRound(makeRound(sid, 0, 1, 2000), p1);
    await repo.saveRound(makeRound(sid, 1, 0.5, 3000), null);

    const s = await repo.getSession(sid);
    expect(s?.roundsCompleted).toBe(2);
    expect(s?.accuracy).toBeCloseTo(0.75);
    expect(s?.score).toBe(40 + 20);
    expect(s?.durationMs).toBe(30000);
    expect(s?.config.typeId).toBe('num-sequence');

    const progress = await repo.getProgress();
    expect(progress.numbers?.recent).toHaveLength(1);
    expect(progress.numbers?.speedFactor).toBeLessThan(1);

    await repo.finishSession(sid, 'completed', { levelReached: 1 }, 5000);
    expect(await repo.getActiveSession()).toBeNull();
    const done = await repo.getSession(sid);
    expect(done?.status).toBe('completed');
    expect(done?.summary?.levelReached).toBe(1);
    expect(await repo.listSessions()).toHaveLength(1);
    expect(await repo.listSessions({ category: 'colors' })).toHaveLength(0);

    const rounds = await repo.roundsOfSession(sid);
    expect(rounds.map((r) => r.index)).toEqual([0, 1]);
    const detail = await repo.roundDetail(rounds[0].id);
    expect(detail?.exercise.recall.type).toBe('keypad');
    expect(detail?.response).toEqual({ type: 'keypad', groups: ['123'] });
    db.close();
  });

  it('rechaza datos inválidos y no guarda nada si falla la transacción', async () => {
    const { db, repo } = await setup();
    const sid = await repo.createSession(config);
    const bad = makeRound(sid, 0, 1);
    bad.record.accuracy = 1.5;
    await expect(repo.saveRound(bad, null)).rejects.toBeInstanceOf(ValidationError);
    const ok = makeRound(sid, 0, 1);
    await repo.saveRound(ok, null);
    // Índice duplicado → error de restricción; la sesión sigue con 1 ronda.
    await expect(repo.saveRound({ ...makeRound(sid, 0, 0.2), record: { ...makeRound(sid, 0, 0.2).record, id: 'otro' } }, null)).rejects.toThrow();
    expect((await repo.getSession(sid))?.roundsCompleted).toBe(1);
    db.close();
  });

  it('descartar una sesión vacía la elimina; con rondas queda como abandonada', async () => {
    const { db, repo } = await setup();
    const empty = await repo.createSession(config);
    await repo.discardSession(empty);
    expect(await repo.getSession(empty)).toBeNull();
    const partial = await repo.createSession(config);
    await repo.saveRound(makeRound(partial, 0, 0.8), null);
    await repo.discardSession(partial);
    expect((await repo.getSession(partial))?.status).toBe('abandoned');
    expect(await repo.allRounds()).toHaveLength(1);
    db.close();
  });

  it('listas personalizadas con validación', async () => {
    const { db, repo } = await setup();
    await expect(repo.saveCustomList({ name: '', kind: 'numbers', items: ['1'] })).rejects.toBeInstanceOf(ValidationError);
    await expect(repo.saveCustomList({ name: 'Mal', kind: 'numbers', items: ['12', 'a3'] })).rejects.toThrow(/números enteros/);
    const id = await repo.saveCustomList({ name: 'Pi', kind: 'numbers', items: ['3', '14', '15', '92'] });
    await repo.saveCustomList({ id, name: 'Pi (editada)', kind: 'numbers', items: ['3', '14', '15', '92', '65'] });
    const lists = await repo.listCustomLists('numbers');
    expect(lists).toHaveLength(1);
    expect(lists[0].name).toBe('Pi (editada)');
    expect(lists[0].items).toHaveLength(5);
    await repo.deleteCustomList(id);
    expect(await repo.listCustomLists()).toHaveLength(0);
    db.close();
  });

  it('ajustes: valores por defecto, saneado y persistencia', async () => {
    const { db, repo } = await setup();
    expect((await repo.getSettings()).theme).toBe('system');
    const saved = await repo.saveSettings({ ...(await repo.getSettings()), theme: 'dark', defaultRounds: 999 });
    expect(saved.defaultRounds).toBe(30);
    expect((await repo.getSettings()).theme).toBe('dark');
    // JSON corrupto en disco → ajustes por defecto, sin romper.
    await db.runAsync(`UPDATE settings SET value_json = '{roto' WHERE key = 'app'`, []);
    expect((await repo.getSettings()).theme).toBe('system');
    db.close();
  });

  it('logros, desafío diario, presets, exportación y borrado', async () => {
    const { db, repo } = await setup();
    await repo.unlockAchievements(['first-round', 'first-round'], 10);
    expect([...(await repo.unlockedAchievements()).keys()]).toEqual(['first-round']);
    const sid = await repo.createSession({ ...config, mode: 'daily' });
    await repo.completeDaily('2026-12-13', sid, 0.6);
    await repo.completeDaily('2026-12-13', sid, 0.9);
    expect(await repo.dailyHistory()).toEqual([expect.objectContaining({ dateKey: '2026-12-13', accuracy: 0.9 })]);
    await expect(repo.savePreset('  ', config)).rejects.toBeInstanceOf(ValidationError);
    await repo.savePreset('Dígitos rápidos', config);
    expect((await repo.listPresets())[0].config.typeId).toBe('num-sequence');
    const dump = await repo.exportAll();
    expect(dump).toHaveProperty('sessions');
    expect((dump.presets as unknown[]).length).toBe(1);
    await repo.deleteAll();
    expect(await repo.listPresets()).toHaveLength(0);
    expect(await repo.unlockedAchievements()).toEqual(new Map());
    db.close();
  });

  it('el historial persiste al cerrar y reabrir la base de datos', async () => {
    const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'nm-')), 'neuromemory.db');
    const first = await setup(file);
    const sid = await first.repo.createSession(config);
    await first.repo.saveRound(makeRound(sid, 0, 0.9), null);
    await first.repo.finishSession(sid, 'completed', null);
    first.db.close();

    const second = await setup(file);
    const sessions = await second.repo.listSessions();
    expect(sessions).toHaveLength(1);
    expect(sessions[0].accuracy).toBeCloseTo(0.9);
    expect(await second.repo.allRounds()).toHaveLength(1);
    second.db.close();
  });
});
