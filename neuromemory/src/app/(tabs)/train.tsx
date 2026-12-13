import { router } from 'expo-router';
import { Alert, Pressable, View } from 'react-native';
import { CATEGORIES, MODES } from '../../domain/catalog';
import { CATEGORY_IDS, MODE_IDS, type ModeId } from '../../domain/core/types';
import { launchSession } from '../../features/session/launch';
import { useAppStore } from '../../store/appStore';
import { CategoryGlyph } from '../../ui/components/CategoryGlyph';
import { Icon, type IconName } from '../../ui/components/Icon';
import { Card, EmptyState, ListRow, Row, Screen, Section, T } from '../../ui/components/primitives';
import { useTheme } from '../../ui/theme/ThemeContext';
import { RADIUS, SPACE } from '../../ui/theme/tokens';
import { useRepoData } from '../../ui/useRepoData';

const MODE_ICONS: Record<ModeId, IconName> = {
  free: 'settings',
  daily: 'calendar',
  progressive: 'stats',
  timeAttack: 'clock',
  endurance: 'flame',
  reverse: 'undo',
  multitask: 'bolt',
  mixed: 'layers',
  assessment: 'target',
};

export default function Train() {
  const t = useTheme();
  const progress = useAppStore((s) => s.progress);
  const { data: presets } = useRepoData((repo) => repo.listPresets());

  return (
    <Screen title="Entrenar" subtitle="Elige qué quieres memorizar o un modo de entrenamiento." tabBarSpace>
      <Section title="Categorías" style={{ marginTop: SPACE.sm }}>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: SPACE.sm }}>
          {CATEGORY_IDS.map((c) => (
            <Card
              key={c}
              onPress={() => router.push({ pathname: '/configure', params: { mode: 'free', category: c } })}
              style={{ width: '48.5%', minHeight: 128 }}
              accessibilityLabel={`${CATEGORIES[c].title}. ${CATEGORIES[c].short}. Nivel ${progress[c]?.level ?? 1}`}
            >
              <View style={{ width: 44, height: 44, borderRadius: RADIUS.md, backgroundColor: t.surfaceAlt, alignItems: 'center', justifyContent: 'center' }}>
                <CategoryGlyph category={c} size={26} />
              </View>
              <T variant="subheading" style={{ marginTop: SPACE.md }} numberOfLines={1}>
                {CATEGORIES[c].title}
              </T>
              <T variant="small" tone="muted" numberOfLines={2}>
                {CATEGORIES[c].short}
              </T>
              <T variant="caption" tone="accent" style={{ marginTop: SPACE.sm }}>
                Nivel {progress[c]?.level ?? 1}
              </T>
            </Card>
          ))}
        </View>
      </Section>

      <Section title="Modos de entrenamiento">
        <Card style={{ paddingVertical: SPACE.xs }}>
          {MODE_IDS.map((m, i) => (
            <View key={m} style={i > 0 ? { borderTopWidth: 1, borderTopColor: t.border } : undefined}>
              <ListRow
                title={MODES[m].title}
                subtitle={MODES[m].short}
                left={
                  <View style={{ width: 36, height: 36, borderRadius: 18, backgroundColor: t.accentSoft, alignItems: 'center', justifyContent: 'center' }}>
                    <Icon name={MODE_ICONS[m]} size={18} color={t.accent} />
                  </View>
                }
                onPress={() => router.push({ pathname: '/configure', params: { mode: m } })}
              />
            </View>
          ))}
        </Card>
      </Section>

      <Section
        title="Mis ejercicios"
        action={
          <T variant="small" tone="accent" onPress={() => router.push('/lists')}>
            Listas propias
          </T>
        }
      >
        {presets && presets.length ? (
          <Card style={{ paddingVertical: SPACE.xs }}>
            {presets.map((p, i) => (
              <View key={p.id} style={i > 0 ? { borderTopWidth: 1, borderTopColor: t.border } : undefined}>
                <ListRow
                  title={p.name}
                  subtitle={`${MODES[p.config.mode]?.title ?? ''}${p.config.category ? ` · ${CATEGORIES[p.config.category].title}` : ''}`}
                  chevron={false}
                  onPress={() => launchSession({ ...p.config, seed: 0 })}
                  right={
                    <Row gap={SPACE.xs}>
                      <Pressable
                        accessibilityRole="button"
                        accessibilityLabel={`Editar ${p.name}`}
                        hitSlop={8}
                        onPress={() => router.push({ pathname: '/configure', params: { presetId: p.id } })}
                        style={{ padding: 6 }}
                      >
                        <Icon name="settings" size={18} color={t.textMuted} />
                      </Pressable>
                      <Pressable
                        accessibilityRole="button"
                        accessibilityLabel={`Eliminar ${p.name}`}
                        hitSlop={8}
                        style={{ padding: 6 }}
                        onPress={() =>
                          Alert.alert('Eliminar ejercicio', `¿Eliminar «${p.name}»?`, [
                            { text: 'Cancelar', style: 'cancel' },
                            {
                              text: 'Eliminar',
                              style: 'destructive',
                              onPress: async () => {
                                await useAppStore.getState().repo?.deletePreset(p.id);
                                useAppStore.getState().bumpData();
                              },
                            },
                          ])
                        }
                      >
                        <Icon name="trash" size={18} color={t.textMuted} />
                      </Pressable>
                      <Icon name="play" size={16} color={t.accent} />
                    </Row>
                  }
                />
              </View>
            ))}
          </Card>
        ) : (
          <Card>
            <EmptyState
              icon="save"
              title="Aún no has guardado ejercicios"
              body="Configura un entrenamiento libre y pulsa «Guardar» para tenerlo siempre a mano."
            />
          </Card>
        )}
      </Section>
    </Screen>
  );
}
