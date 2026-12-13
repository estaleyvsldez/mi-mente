import { router, useLocalSearchParams } from 'expo-router';
import { useMemo, useState } from 'react';
import { Alert, Pressable, ScrollView, TextInput, View } from 'react-native';
import { CATEGORIES, EXERCISE_TYPES, MODES, typesOfCategory } from '../domain/catalog';
import { PICTOGRAM_GROUP_LABELS } from '../domain/content/pictograms';
import {
  CATEGORY_IDS,
  MODE_IDS,
  PICTOGRAM_GROUPS,
  type CategoryId,
  type DifficultyParams,
  type ExerciseTypeId,
  type ModeId,
  type PictogramGroup,
} from '../domain/core/types';
import { EXPOSURE_PRESETS_MS, MAX_LEVEL, paramsForLevel } from '../domain/difficulty/levels';
import { ASSESSMENT_BATTERY, dailyPlan, MODE_DEFAULTS, type SessionConfig } from '../domain/modes/planner';
import { dayKey, formatSeconds } from '../domain/stats/dates';
import { baseConfig, launchSession } from '../features/session/launch';
import { useAppStore } from '../store/appStore';
import { useSessionStore } from '../store/sessionStore';
import { CategoryGlyph } from '../ui/components/CategoryGlyph';
import { Icon } from '../ui/components/Icon';
import { Button, Card, ChipGroup, Divider, Row, Screen, Section, Segmented, Stepper, T, ToggleRow } from '../ui/components/primitives';
import { useTheme } from '../ui/theme/ThemeContext';
import { FONTS, RADIUS, SPACE } from '../ui/theme/tokens';
import { useRepoData } from '../ui/useRepoData';

type DifficultyKind = 'adaptive' | 'level' | 'custom';
type SpeedChoice = 'auto' | 'level' | number;
type LimitChoice = 'level' | 'none' | number;

const CATEGORY_MODES: ModeId[] = ['free', 'progressive', 'timeAttack', 'endurance', 'reverse', 'multitask'];
const ROUND_MODES: ModeId[] = ['free', 'endurance', 'reverse', 'multitask', 'mixed'];
const TYPE_MODES: ModeId[] = ['free', 'progressive'];
const DIFFICULTY_MODES: ModeId[] = ['free', 'progressive', 'endurance', 'reverse', 'multitask', 'mixed', 'timeAttack'];

const pct = (x: number) => `${Math.round(x * 100)} %`;

export default function Configure() {
  const t = useTheme();
  const params = useLocalSearchParams<{ mode?: string; category?: string; presetId?: string; type?: string; listId?: string }>();
  const progress = useAppStore((s) => s.progress);
  const settings = useAppStore((s) => s.settings);
  const busy = useSessionStore((s) => s.busy);
  const sessionError = useSessionStore((s) => s.error);
  const { data: lists } = useRepoData((repo) => repo.listCustomLists());
  const { data: presets } = useRepoData((repo) => repo.listPresets());

  const initialMode = (MODE_IDS as readonly string[]).includes(params.mode ?? '') ? (params.mode as ModeId) : 'free';
  const initialCategory = (CATEGORY_IDS as readonly string[]).includes(params.category ?? '')
    ? (params.category as CategoryId)
    : params.type && params.type in EXERCISE_TYPES
      ? EXERCISE_TYPES[params.type as ExerciseTypeId].category
      : null;

  const [mode, setMode] = useState<ModeId>(initialMode);
  const [category, setCategory] = useState<CategoryId | null>(initialCategory ?? (initialMode === 'free' || initialMode === 'progressive' ? 'numbers' : null));
  const initialType = params.type && params.type in EXERCISE_TYPES ? (params.type as ExerciseTypeId) : null;
  const [typeId, setTypeId] = useState<ExerciseTypeId | null>(initialType);
  const [difficulty, setDifficulty] = useState<DifficultyKind>('adaptive');
  const [level, setLevel] = useState(progress[initialCategory ?? 'numbers']?.level ?? 1);
  const [custom, setCustom] = useState<DifficultyParams>(() =>
    paramsForLevel(initialCategory ?? 'numbers', progress[initialCategory ?? 'numbers']?.level ?? 1),
  );
  const [speed, setSpeed] = useState<SpeedChoice>(settings.autoSpeed ? 'auto' : 'level');
  const [limit, setLimit] = useState<LimitChoice>('level');
  const [rounds, setRounds] = useState(settings.defaultRounds);
  const [reverse, setReverse] = useState(false);
  const [simultaneous, setSimultaneous] = useState(false);
  const [groups, setGroups] = useState<PictogramGroup[]>([]);
  const [relation, setRelation] = useState<'related' | 'unrelated'>('unrelated');
  const [multitask, setMultitask] = useState(false);
  const [listId, setListId] = useState<string | null>(typeof params.listId === 'string' ? params.listId : null);
  const [presetName, setPresetName] = useState('');
  const [showSave, setShowSave] = useState(false);
  const [loadedPreset, setLoadedPreset] = useState(false);
  const [today] = useState(() => dayKey(Date.now()));

  // Cargar un ejercicio guardado para editarlo.
  const presetToLoad = !loadedPreset && params.presetId && presets ? presets.find((x) => x.id === params.presetId) : undefined;
  if (presetToLoad) {
    const p = presetToLoad;
    const c = p.config;
    setLoadedPreset(true);
    setMode(c.mode);
    setCategory(c.category);
    setTypeId(c.typeId);
    setRounds(c.rounds ?? settings.defaultRounds);
    setDifficulty(c.difficulty.kind);
    if (c.difficulty.kind === 'level') setLevel(c.difficulty.level);
    if (c.difficulty.kind === 'custom') setCustom(c.difficulty.params);
    setSpeed(c.exposureOverrideMs ? c.exposureOverrideMs : c.autoSpeed ? 'auto' : 'level');
    setLimit(c.responseLimitOverrideMs === undefined ? 'level' : c.responseLimitOverrideMs === null ? 'none' : c.responseLimitOverrideMs);
    setReverse(c.options.recallOrder === 'reverse');
    setSimultaneous(c.options.presentationOrder === 'simultaneous');
    setGroups(c.options.pictogramGroups ?? []);
    setRelation(c.options.wordRelation ?? 'unrelated');
    setMultitask(!!c.options.multitask);
    setListId(c.options.customListId ?? null);
    setPresetName(p.name);
  }

  const typeInfo = typeId ? EXERCISE_TYPES[typeId] : null;
  const effectiveCategory: CategoryId = category ?? 'numbers';
  const categoryRequired = mode === 'free' || mode === 'progressive';
  const showCategory = CATEGORY_MODES.includes(mode);
  const showType = TYPE_MODES.includes(mode) && !!category;
  const showDifficulty = DIFFICULTY_MODES.includes(mode);
  const showRounds = ROUND_MODES.includes(mode);
  const showOptions = mode === 'free' && !!typeInfo;
  const compatibleLists = (lists ?? []).filter((l) => typeInfo?.customListKind === l.kind);

  const preview = useMemo(() => {
    if (difficulty === 'custom') return custom;
    const lv = difficulty === 'level' ? level : (progress[effectiveCategory]?.level ?? 1);
    const sf = speed === 'auto' ? (progress[effectiveCategory]?.speedFactor ?? 1) : 1;
    return paramsForLevel(effectiveCategory, lv, sf);
  }, [difficulty, custom, level, progress, effectiveCategory, speed]);

  const buildConfig = (): SessionConfig => {
    const base = baseConfig(mode, showCategory ? category : null);
    const list = lists?.find((l) => l.id === listId) ?? null;
    return {
      ...base,
      typeId: showType ? typeId : null,
      rounds: showRounds ? rounds : null,
      difficulty: difficulty === 'adaptive' ? { kind: 'adaptive' } : difficulty === 'level' ? { kind: 'level', level } : { kind: 'custom', params: custom },
      autoSpeed: speed === 'auto',
      exposureOverrideMs: typeof speed === 'number' ? speed : null,
      responseLimitOverrideMs: difficulty === 'custom' || limit === 'level' ? undefined : limit === 'none' ? null : limit,
      options:
        mode === 'free'
          ? {
              recallOrder: reverse ? 'reverse' : 'forward',
              presentationOrder: simultaneous ? 'simultaneous' : 'sequential',
              pictogramGroups: groups,
              wordRelation: relation,
              multitask,
              customItems: list && typeInfo?.customListKind === list.kind ? list.items : null,
              customListId: list && typeInfo?.customListKind === list.kind ? list.id : null,
            }
          : {},
    };
  };

  const start = async () => {
    if (categoryRequired && !category) return Alert.alert('Elige una categoría');
    await launchSession(buildConfig());
  };

  const savePreset = async () => {
    try {
      const repo = useAppStore.getState().repo;
      if (!repo) return;
      if (params.presetId && loadedPreset) await repo.deletePreset(params.presetId);
      await repo.savePreset(presetName, { ...buildConfig(), seed: 0 });
      useAppStore.getState().bumpData();
      setShowSave(false);
      Alert.alert('Ejercicio guardado', `«${presetName.trim()}» está en Entrenar › Mis ejercicios.`);
    } catch (e) {
      Alert.alert('No se pudo guardar', e instanceof Error ? e.message : String(e));
    }
  };

  const setCat = (c: CategoryId | null) => {
    setCategory(c);
    setTypeId(null);
    setListId(null);
    if (c) {
      setLevel(progress[c]?.level ?? 1);
      setCustom(paramsForLevel(c, progress[c]?.level ?? 1));
    }
  };

  return (
    <Screen
      back
      title={MODES[mode].title}
      subtitle={MODES[mode].description}
      footer={
        <View style={{ gap: SPACE.sm }}>
          {sessionError ? (
            <T variant="small" tone="danger">
              {sessionError}
            </T>
          ) : null}
          <Row gap={SPACE.sm}>
            {mode === 'free' ? <Button label="Guardar" variant="ghost" icon="save" onPress={() => setShowSave((v) => !v)} style={{ flex: 1 }} /> : null}
            <Button label="Empezar" icon="play" loading={busy} onPress={start} style={{ flex: 2 }} />
          </Row>
        </View>
      }
    >
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: SPACE.sm }} style={{ marginHorizontal: -SPACE.lg }}>
        <View style={{ width: SPACE.lg - SPACE.sm }} />
        {MODE_IDS.map((m) => (
          <Pressable
            key={m}
            accessibilityRole="radio"
            accessibilityState={{ selected: m === mode }}
            onPress={() => {
              setMode(m);
              if ((m === 'free' || m === 'progressive') && !category) setCat('numbers');
            }}
            style={{
              paddingHorizontal: 14,
              paddingVertical: 8,
              borderRadius: RADIUS.pill,
              borderWidth: 1,
              borderColor: m === mode ? t.accent : t.border,
              backgroundColor: m === mode ? t.accentSoft : t.surface,
            }}
          >
            <T variant="small" style={{ color: m === mode ? t.accent : t.text, fontFamily: FONTS.bodySemibold }}>
              {MODES[m].title}
            </T>
          </Pressable>
        ))}
        <View style={{ width: SPACE.lg - SPACE.sm }} />
      </ScrollView>

      {showSave ? (
        <Card style={{ marginTop: SPACE.lg }}>
          <T variant="bodyStrong">Guardar como ejercicio propio</T>
          <TextInput
            value={presetName}
            onChangeText={setPresetName}
            placeholder="Nombre (p. ej. Dígitos rápidos)"
            placeholderTextColor={t.textFaint}
            maxLength={40}
            accessibilityLabel="Nombre del ejercicio"
            style={{
              marginTop: SPACE.sm,
              height: 48,
              borderRadius: RADIUS.md,
              borderWidth: 1,
              borderColor: t.border,
              color: t.text,
              paddingHorizontal: SPACE.md,
              fontFamily: FONTS.bodyMedium,
              fontSize: 16,
              backgroundColor: t.bg,
            }}
          />
          <Button label="Guardar" size="md" onPress={savePreset} disabled={!presetName.trim()} style={{ marginTop: SPACE.md }} />
        </Card>
      ) : null}

      {mode === 'daily' ? (
        <Section title="Ejercicios de hoy">
          <Card>
            {dailyPlan(today).map((p, i) => (
              <Row key={i} gap={SPACE.md} style={{ paddingVertical: SPACE.sm }}>
                <CategoryGlyph category={p.category} size={22} />
                <View style={{ flex: 1 }}>
                  <T variant="bodyStrong">{EXERCISE_TYPES[p.typeId].title}</T>
                  <T variant="small" tone="muted">
                    {CATEGORIES[p.category].title} · nivel {progress[p.category]?.level ?? 1}
                  </T>
                </View>
              </Row>
            ))}
          </Card>
        </Section>
      ) : null}

      {mode === 'assessment' ? (
        <Section title={`Batería estandarizada · ${ASSESSMENT_BATTERY.length} pruebas`}>
          <Card>
            {ASSESSMENT_BATTERY.map((b, i) => (
              <Row key={i} gap={SPACE.md} style={{ paddingVertical: SPACE.sm }}>
                <CategoryGlyph category={EXERCISE_TYPES[b.typeId].category} size={22} />
                <View style={{ flex: 1 }}>
                  <T variant="bodyStrong">{EXERCISE_TYPES[b.typeId].title}</T>
                  <T variant="small" tone="muted">
                    {b.params.itemCount} elementos · {formatSeconds(b.params.exposureMs)}
                  </T>
                </View>
              </Row>
            ))}
            <Divider />
            <T variant="small" tone="muted">
              Los parámetros son siempre los mismos; el contenido cambia en cada intento para que no puedas memorizar la prueba. El índice (0–100) es la media
              de precisión y no modifica tus niveles. No es una medida clínica.
            </T>
          </Card>
        </Section>
      ) : null}

      {mode === 'progressive' ? (
        <Card style={{ marginTop: SPACE.lg }}>
          <T variant="small" tone="muted">
            Empiezas en el nivel elegido. Cada ronda con un {pct(MODE_DEFAULTS.progressivePassAccuracy)} o más sube un nivel; por debajo pierdes una vida.
            Tienes {MODE_DEFAULTS.progressiveLives}.
          </T>
        </Card>
      ) : null}

      {showCategory ? (
        <Section title="Categoría">
          <ChipGroup
            label="Categoría"
            options={[
              ...(categoryRequired ? [] : [{ value: 'all' as const, label: 'Todas' }]),
              ...CATEGORY_IDS.map((c) => ({ value: c, label: CATEGORIES[c].title })),
            ]}
            selected={[category ?? 'all']}
            onToggle={(v) => setCat(v === 'all' ? null : (v as CategoryId))}
          />
        </Section>
      ) : null}

      {showType ? (
        <Section title="Ejercicio">
          <Card style={{ paddingVertical: SPACE.xs }}>
            {[null, ...typesOfCategory(effectiveCategory).map((x) => x.id)].map((id, i) => {
              const active = id === typeId;
              const info = id ? EXERCISE_TYPES[id] : null;
              return (
                <Pressable
                  key={id ?? 'rotate'}
                  accessibilityRole="radio"
                  accessibilityState={{ selected: active }}
                  onPress={() => {
                    setTypeId(id);
                    setListId(null);
                    setGroups([]);
                  }}
                  style={{
                    flexDirection: 'row',
                    gap: SPACE.md,
                    alignItems: 'center',
                    paddingVertical: SPACE.md,
                    borderTopWidth: i ? 1 : 0,
                    borderTopColor: t.border,
                  }}
                >
                  <View
                    style={{
                      width: 22,
                      height: 22,
                      borderRadius: 11,
                      borderWidth: 2,
                      borderColor: active ? t.accent : t.borderStrong,
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}
                  >
                    {active ? <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: t.accent }} /> : null}
                  </View>
                  <View style={{ flex: 1 }}>
                    <T variant="bodyStrong">{info ? info.title : 'Variado'}</T>
                    <T variant="small" tone="muted">
                      {info ? info.description : 'Alterna entre todos los ejercicios de la categoría.'}
                    </T>
                  </View>
                </Pressable>
              );
            })}
          </Card>
        </Section>
      ) : null}

      {showOptions && typeInfo ? (
        <Section title="Opciones del ejercicio">
          <Card style={{ gap: SPACE.md }}>
            {typeInfo.supportsReverse ? (
              <Segmented
                label="Orden de recuerdo"
                value={reverse ? 'r' : 'f'}
                onChange={(v) => setReverse(v === 'r')}
                options={[
                  { value: 'f', label: 'Orden exacto' },
                  { value: 'r', label: 'Orden inverso' },
                ]}
              />
            ) : null}
            {typeInfo.supportsSimultaneous ? (
              <Segmented
                label="Presentación"
                value={simultaneous ? 's' : 'q'}
                onChange={(v) => setSimultaneous(v === 's')}
                options={[
                  { value: 'q', label: 'Uno a uno' },
                  { value: 's', label: 'Todos a la vez' },
                ]}
              />
            ) : null}
            {typeInfo.usesWordRelation && !listId ? (
              <Segmented
                label="Palabras"
                value={relation}
                onChange={setRelation}
                options={[
                  { value: 'unrelated', label: 'Sin relación' },
                  { value: 'related', label: 'Relacionadas' },
                ]}
              />
            ) : null}
            {typeInfo.usesPictograms ? (
              <View style={{ gap: SPACE.sm }}>
                <T variant="small" tone="muted">
                  Conjuntos de imágenes{' '}
                  {groups.length === 0
                    ? `(por defecto: ${(typeInfo.defaultPictograms ?? []).map((g) => PICTOGRAM_GROUP_LABELS[g].toLowerCase()).join(', ')})`
                    : ''}
                </T>
                <ChipGroup
                  label="Conjuntos de imágenes"
                  options={PICTOGRAM_GROUPS.map((g) => ({ value: g, label: PICTOGRAM_GROUP_LABELS[g] }))}
                  selected={groups}
                  onToggle={(g) => setGroups((cur) => (cur.includes(g) ? cur.filter((x) => x !== g) : [...cur, g]))}
                />
              </View>
            ) : null}
            {typeInfo.supportsMultitask ? (
              <ToggleRow label="Tarea secundaria" hint="Comprobaciones rápidas intercaladas (multitarea)." value={multitask} onChange={setMultitask} />
            ) : null}
            {typeInfo.customListKind ? (
              <View style={{ gap: SPACE.sm }}>
                <Row style={{ justifyContent: 'space-between' }}>
                  <T variant="small" tone="muted">
                    Entrenar con una lista propia
                  </T>
                  <T variant="small" tone="accent" onPress={() => router.push({ pathname: '/lists/edit', params: { kind: typeInfo.customListKind } })}>
                    Nueva lista
                  </T>
                </Row>
                {compatibleLists.length ? (
                  <ChipGroup
                    label="Lista propia"
                    options={[
                      { value: 'none', label: 'Contenido generado' },
                      ...compatibleLists.map((l) => ({ value: l.id, label: `${l.name} (${l.items.length})` })),
                    ]}
                    selected={[listId ?? 'none']}
                    onToggle={(v) => setListId(v === 'none' ? null : v)}
                  />
                ) : (
                  <T variant="small" tone="faint">
                    No tienes listas de {typeInfo.customListKind === 'numbers' ? 'números' : typeInfo.customListKind === 'words' ? 'palabras' : 'frases'}{' '}
                    todavía.
                  </T>
                )}
                {listId ? (
                  <T variant="small" tone="muted">
                    Con listas propias el nivel adaptativo no cambia. La cantidad de elementos indica cuántos se presentan de la lista (un tramo consecutivo).
                  </T>
                ) : null}
              </View>
            ) : null}
          </Card>
        </Section>
      ) : null}

      {showDifficulty ? (
        <Section title="Dificultad">
          <Card style={{ gap: SPACE.md }}>
            <Segmented
              label="Tipo de dificultad"
              value={difficulty}
              onChange={setDifficulty}
              options={[
                { value: 'adaptive', label: 'Adaptativa' },
                { value: 'level', label: 'Nivel fijo' },
                ...(mode === 'free' ? [{ value: 'custom' as const, label: 'Personalizada' }] : []),
              ]}
            />
            {difficulty === 'adaptive' ? (
              <T variant="small" tone="muted">
                {category
                  ? `Se usa tu nivel actual en ${CATEGORIES[category].title.toLowerCase()} (${progress[category]?.level ?? 1}). Sube con 3 rondas seguidas del 85 % o más y constantes; baja si la precisión cae del 55 %.`
                  : 'Cada ronda usa tu nivel actual en su categoría.'}
              </T>
            ) : null}
            {difficulty === 'level' ? (
              <>
                <Stepper label="Nivel" value={level} min={1} max={MAX_LEVEL} onChange={setLevel} hint="No modifica tu nivel adaptativo." />
              </>
            ) : null}
            {difficulty === 'custom' ? (
              <View>
                <Stepper label="Elementos" value={custom.itemCount} min={1} max={40} onChange={(v) => setCustom({ ...custom, itemCount: v })} />
                <Stepper
                  label="Exposición"
                  value={custom.exposureMs}
                  min={200}
                  max={5000}
                  step={100}
                  format={formatSeconds}
                  onChange={(v) => setCustom({ ...custom, exposureMs: v })}
                  hint="Tiempo de cada elemento"
                />
                <Stepper
                  label="Pausa entre elementos"
                  value={custom.isiMs}
                  min={0}
                  max={2000}
                  step={50}
                  format={formatSeconds}
                  onChange={(v) => setCustom({ ...custom, isiMs: v })}
                />
                <Stepper
                  label="Retención"
                  value={custom.retentionDelayMs}
                  min={0}
                  max={15000}
                  step={500}
                  format={formatSeconds}
                  onChange={(v) => setCustom({ ...custom, retentionDelayMs: v })}
                  hint="Espera antes de responder"
                />
                <Stepper
                  label="Similitud de distractores"
                  value={custom.distractorSimilarity}
                  min={0}
                  max={1}
                  step={0.1}
                  format={pct}
                  onChange={(v) => setCustom({ ...custom, distractorSimilarity: v })}
                />
                <Stepper
                  label="Información simultánea"
                  value={custom.simultaneous}
                  min={1}
                  max={6}
                  onChange={(v) => setCustom({ ...custom, simultaneous: v })}
                  hint="Bloques, secuencias o colores a la vez"
                />
                <Stepper
                  label="Complejidad"
                  value={custom.complexity}
                  min={0}
                  max={1}
                  step={0.1}
                  format={pct}
                  onChange={(v) => setCustom({ ...custom, complexity: v })}
                  hint="Longitud de números y palabras"
                />
                <T variant="small" tone="muted" style={{ marginTop: SPACE.sm }}>
                  Con dificultad personalizada el nivel adaptativo no cambia.
                </T>
              </View>
            ) : null}
          </Card>
        </Section>
      ) : null}

      {showDifficulty && difficulty !== 'custom' ? (
        <Section title="Velocidad de presentación">
          <Card style={{ gap: SPACE.md }}>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: SPACE.sm }}>
              {(['auto', 'level', ...EXPOSURE_PRESETS_MS] as SpeedChoice[]).map((s) => {
                const active = s === speed;
                return (
                  <Pressable
                    key={String(s)}
                    accessibilityRole="radio"
                    accessibilityState={{ selected: active }}
                    onPress={() => setSpeed(s)}
                    style={{
                      paddingHorizontal: 14,
                      paddingVertical: 9,
                      borderRadius: RADIUS.pill,
                      borderWidth: 1,
                      borderColor: active ? t.accent : t.border,
                      backgroundColor: active ? t.accentSoft : t.bg,
                    }}
                  >
                    <T variant="small" style={{ color: active ? t.accent : t.text, fontFamily: FONTS.bodySemibold }}>
                      {s === 'auto' ? 'Automática' : s === 'level' ? 'Del nivel' : formatSeconds(s)}
                    </T>
                  </Pressable>
                );
              })}
            </View>
            <T variant="small" tone="muted">
              {speed === 'auto'
                ? 'Se acorta un 10 % tras una ronda del 90 % o más y se alarga un 12 % por debajo del 60 %, sin cambiar de nivel.'
                : speed === 'level'
                  ? 'Usa la exposición que marca el nivel.'
                  : `Cada elemento se mostrará ${formatSeconds(speed)}. Con una velocidad fija el nivel adaptativo no cambia.`}
            </T>
          </Card>
        </Section>
      ) : null}

      {showDifficulty && difficulty !== 'custom' && mode !== 'timeAttack' ? (
        <Section title="Tiempo para responder">
          <Segmented
            label="Tiempo para responder"
            value={limit}
            onChange={setLimit}
            options={[
              { value: 'level', label: 'Del nivel' },
              { value: 'none', label: 'Sin límite' },
              { value: 15000, label: '15 s' },
              { value: 30000, label: '30 s' },
              { value: 60000, label: '60 s' },
            ]}
          />
        </Section>
      ) : null}
      {difficulty === 'custom' && showDifficulty ? (
        <Section title="Tiempo para responder">
          <Segmented
            label="Tiempo para responder"
            value={custom.responseTimeLimitMs === null ? 'none' : custom.responseTimeLimitMs}
            onChange={(v) => setCustom({ ...custom, responseTimeLimitMs: v === 'none' ? null : (v as number) })}
            options={[
              { value: 'none', label: 'Sin límite' },
              { value: 15000, label: '15 s' },
              { value: 30000, label: '30 s' },
              { value: 60000, label: '60 s' },
              { value: 120000, label: '2 min' },
            ]}
          />
        </Section>
      ) : null}

      {showRounds ? (
        <Section title="Duración de la sesión">
          <Card>
            <Stepper
              label="Rondas"
              value={rounds}
              min={1}
              max={mode === 'endurance' ? 40 : 30}
              onChange={setRounds}
              hint={mode === 'endurance' ? 'Resistencia recomienda 20 o más' : undefined}
            />
          </Card>
        </Section>
      ) : null}

      {showDifficulty ? (
        <Card style={{ marginTop: SPACE.xl, backgroundColor: t.surfaceAlt }}>
          <Row gap={SPACE.sm}>
            <Icon name="info" size={18} color={t.ion} />
            <T variant="small" tone="muted" style={{ flex: 1 }}>
              {category || mode === 'free' ? `Vista previa (${CATEGORIES[effectiveCategory].title.toLowerCase()}): ` : 'Ejemplo (números): '}
              {preview.itemCount} elementos · {formatSeconds(typeof speed === 'number' && difficulty !== 'custom' ? speed : preview.exposureMs)} por elemento ·
              retención {formatSeconds(preview.retentionDelayMs)} · distractores {pct(preview.distractorSimilarity)}
            </T>
          </Row>
        </Card>
      ) : null}
    </Screen>
  );
}
