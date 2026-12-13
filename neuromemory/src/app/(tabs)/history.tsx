import { router } from 'expo-router';
import { useState } from 'react';
import { Pressable, View } from 'react-native';
import type { StoredSession } from '../../data/repository';
import { CATEGORIES, MODES } from '../../domain/catalog';
import { CATEGORY_IDS, MODE_IDS, type CategoryId, type ModeId } from '../../domain/core/types';
import { dayKey, formatDateTime, formatDuration } from '../../domain/stats/dates';
import { CategoryGlyph } from '../../ui/components/CategoryGlyph';
import { Icon } from '../../ui/components/Icon';
import { Button, Card, ChipGroup, EmptyState, Pill, Row, Screen, Section, T } from '../../ui/components/primitives';
import { useTheme } from '../../ui/theme/ThemeContext';
import { RADIUS, SPACE } from '../../ui/theme/tokens';
import { useRepoData } from '../../ui/useRepoData';

const PAGE = 30;
const pct = (x: number) => `${Math.round(x * 100)} %`;

function dayTitle(ts: number): string {
  const today = dayKey(Date.now());
  const yesterday = dayKey(Date.now() - 86400000);
  const k = dayKey(ts);
  if (k === today) return 'Hoy';
  if (k === yesterday) return 'Ayer';
  return new Date(ts).toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
}

export default function History() {
  const t = useTheme();
  const [category, setCategory] = useState<CategoryId | null>(null);
  const [mode, setMode] = useState<ModeId | null>(null);
  const [limit, setLimit] = useState(PAGE);
  const [comparing, setComparing] = useState(false);
  const [picked, setPicked] = useState<string[]>([]);
  const { data, loading } = useRepoData((repo) => repo.listSessions({ category, mode, limit: limit + 1 }), [category, mode, limit]);
  const sessions = (data ?? []).slice(0, limit);
  const hasMore = (data?.length ?? 0) > limit;

  const groups: Array<{ title: string; items: StoredSession[] }> = [];
  for (const s of sessions) {
    const title = dayTitle(s.startedAt);
    const last = groups[groups.length - 1];
    if (last && last.title === title) last.items.push(s);
    else groups.push({ title, items: [s] });
  }

  const onPress = (s: StoredSession) => {
    if (!comparing) {
      router.push({ pathname: '/session-detail/[id]', params: { id: s.id } });
      return;
    }
    setPicked((p) => (p.includes(s.id) ? p.filter((x) => x !== s.id) : [...p.slice(-1), s.id]));
  };
  const pickedSessions = picked.map((id) => sessions.find((s) => s.id === id)).filter((s): s is StoredSession => !!s);

  return (
    <Screen
      title="Historial"
      subtitle="Todas tus sesiones guardadas en este dispositivo."
      tabBarSpace
      right={
        <Pressable
          accessibilityRole="switch"
          accessibilityState={{ checked: comparing }}
          accessibilityLabel="Comparar dos sesiones"
          onPress={() => {
            setComparing((c) => !c);
            setPicked([]);
          }}
          style={{ paddingHorizontal: 14, paddingVertical: 8, borderRadius: RADIUS.pill, backgroundColor: comparing ? t.accentSoft : t.surfaceAlt }}
        >
          <T variant="small" style={{ color: comparing ? t.accent : t.text, fontFamily: 'Inter_600SemiBold' }}>
            {comparing ? 'Listo' : 'Comparar'}
          </T>
        </Pressable>
      }
    >
      <View style={{ gap: SPACE.sm, marginTop: SPACE.lg }}>
        <ChipGroup
          label="Filtrar por categoría"
          horizontal
          options={CATEGORY_IDS.map((c) => ({ value: c, label: CATEGORIES[c].title }))}
          selected={category ? [category] : []}
          onToggle={(c) => {
            setCategory((cur) => (cur === c ? null : c));
            setLimit(PAGE);
          }}
        />
        <ChipGroup
          label="Filtrar por modo"
          horizontal
          options={MODE_IDS.map((m) => ({ value: m, label: MODES[m].title }))}
          selected={mode ? [mode] : []}
          onToggle={(m) => {
            setMode((cur) => (cur === m ? null : m));
            setLimit(PAGE);
          }}
        />
      </View>

      {comparing ? (
        <Card style={{ marginTop: SPACE.lg }} accent={t.ion}>
          {pickedSessions.length < 2 ? (
            <T tone="muted">Selecciona dos sesiones para compararlas ({pickedSessions.length}/2).</T>
          ) : (
            <Comparison a={pickedSessions[0]} b={pickedSessions[1]} />
          )}
        </Card>
      ) : null}

      {!loading && sessions.length === 0 ? (
        <EmptyState
          icon="history"
          title={category || mode ? 'Sin sesiones con estos filtros' : 'Aún no hay historial'}
          body={category || mode ? 'Prueba a quitar algún filtro.' : 'Cada sesión que completes quedará guardada aquí con todos sus detalles.'}
          action={!category && !mode ? <Button label="Empezar a entrenar" icon="play" onPress={() => router.push('/train')} /> : undefined}
        />
      ) : null}

      {groups.map((g) => (
        <Section key={g.title} title={g.title.charAt(0).toUpperCase() + g.title.slice(1)}>
          <View style={{ gap: SPACE.sm }}>
            {g.items.map((s) => {
              const selected = picked.includes(s.id);
              return (
                <Card
                  key={s.id}
                  onPress={() => onPress(s)}
                  accent={selected ? t.ion : undefined}
                  accessibilityLabel={`${MODES[s.mode].title}${s.category ? `, ${CATEGORIES[s.category].title}` : ''}. Precisión ${pct(s.accuracy)}, ${s.score} puntos, ${s.roundsCompleted} rondas.${selected ? ' Seleccionada.' : ''}`}
                >
                  <Row gap={SPACE.md}>
                    <View
                      style={{ width: 40, height: 40, borderRadius: RADIUS.md, backgroundColor: t.surfaceAlt, alignItems: 'center', justifyContent: 'center' }}
                    >
                      {s.category ? <CategoryGlyph category={s.category} size={22} /> : <Icon name="layers" size={20} color={t.textMuted} />}
                    </View>
                    <View style={{ flex: 1 }}>
                      <T variant="bodyStrong" numberOfLines={1}>
                        {MODES[s.mode].title}
                        {s.category ? ` · ${CATEGORIES[s.category].title}` : ''}
                      </T>
                      <T variant="small" tone="muted">
                        {new Date(s.startedAt).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })} · {s.roundsCompleted} ronda
                        {s.roundsCompleted === 1 ? '' : 's'} · {formatDuration(s.durationMs)}
                        {s.maxLevel ? ` · nivel ${s.maxLevel}` : ''}
                      </T>
                    </View>
                    <View style={{ alignItems: 'flex-end', gap: 2 }}>
                      <T variant="subheading">{pct(s.accuracy)}</T>
                      {s.status === 'abandoned' ? (
                        <Pill label="Incompleta" tone="danger" />
                      ) : (
                        <T variant="small" tone="muted">
                          {s.score} pts
                        </T>
                      )}
                    </View>
                    {comparing ? <Icon name={selected ? 'check' : 'plus'} size={18} color={selected ? t.ion : t.textFaint} /> : null}
                  </Row>
                </Card>
              );
            })}
          </View>
        </Section>
      ))}
      {hasMore ? <Button label="Cargar más" variant="secondary" onPress={() => setLimit((l) => l + PAGE)} style={{ marginTop: SPACE.lg }} /> : null}
    </Screen>
  );
}

function Comparison({ a, b }: { a: StoredSession; b: StoredSession }) {
  const [older, newer] = a.startedAt <= b.startedAt ? [a, b] : [b, a];
  const rows: Array<{ label: string; o: string; n: string; delta: number }> = [
    { label: 'Precisión', o: pct(older.accuracy), n: pct(newer.accuracy), delta: newer.accuracy - older.accuracy },
    { label: 'Puntuación', o: String(older.score), n: String(newer.score), delta: newer.score - older.score },
    { label: 'Rondas', o: String(older.roundsCompleted), n: String(newer.roundsCompleted), delta: 0 },
    { label: 'Nivel máximo', o: String(older.maxLevel), n: String(newer.maxLevel), delta: newer.maxLevel - older.maxLevel },
    { label: 'Duración', o: formatDuration(older.durationMs), n: formatDuration(newer.durationMs), delta: 0 },
  ];
  return (
    <View style={{ gap: SPACE.sm }}>
      <Row>
        <T variant="caption" tone="muted" style={{ flex: 1.2 }}>
          {' '}
        </T>
        <T variant="caption" tone="muted" style={{ flex: 1, textAlign: 'right' }}>
          {formatDateTime(older.startedAt)}
        </T>
        <T variant="caption" tone="muted" style={{ flex: 1, textAlign: 'right' }}>
          {formatDateTime(newer.startedAt)}
        </T>
      </Row>
      {rows.map((r) => (
        <Row key={r.label}>
          <T variant="small" tone="muted" style={{ flex: 1.2 }}>
            {r.label}
          </T>
          <T variant="bodyStrong" style={{ flex: 1, textAlign: 'right' }}>
            {r.o}
          </T>
          <T variant="bodyStrong" tone={r.delta > 0 ? 'success' : r.delta < 0 ? 'danger' : 'default'} style={{ flex: 1, textAlign: 'right' }}>
            {r.n}
            {r.delta > 0 ? ' ▲' : r.delta < 0 ? ' ▼' : ''}
          </T>
        </Row>
      ))}
      {older.mode !== newer.mode || older.category !== newer.category ? (
        <T variant="small" tone="faint">
          Atención: son sesiones de modos o categorías distintas, la comparación es orientativa.
        </T>
      ) : null}
    </View>
  );
}
