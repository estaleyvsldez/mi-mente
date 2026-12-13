import { router } from 'expo-router';
import { Alert, Pressable, View } from 'react-native';
import { EXERCISE_TYPES } from '../../domain/catalog';
import type { CustomList, CustomListKind } from '../../domain/settings';
import { shortDate } from '../../domain/stats/dates';
import { useAppStore } from '../../store/appStore';
import { Icon } from '../../ui/components/Icon';
import { Button, Card, EmptyState, Row, Screen, Section, T } from '../../ui/components/primitives';
import { useTheme } from '../../ui/theme/ThemeContext';
import { SPACE } from '../../ui/theme/tokens';
import { useRepoData } from '../../ui/useRepoData';

const KIND_LABEL: Record<CustomListKind, { title: string; empty: string }> = {
  numbers: { title: 'Números', empty: 'p. ej. tu lista de 20 números' },
  words: { title: 'Palabras', empty: 'vocabulario, nombres, conceptos' },
  phrases: { title: 'Frases', empty: 'citas, definiciones, textos breves' },
};
const KINDS: CustomListKind[] = ['numbers', 'words', 'phrases'];

/** Primer tipo de ejercicio que acepta listas de este tipo. */
function defaultTypeFor(kind: CustomListKind) {
  return Object.values(EXERCISE_TYPES).find((t) => t.customListKind === kind)!;
}

export default function ListsScreen() {
  const t = useTheme();
  const { data, loading } = useRepoData((repo) => repo.listCustomLists());
  const lists = data ?? [];

  const remove = (l: CustomList) =>
    Alert.alert(`¿Eliminar «${l.name}»?`, 'Los ejercicios ya realizados con esta lista se conservan en el historial.', [
      { text: 'Cancelar', style: 'cancel' },
      {
        text: 'Eliminar',
        style: 'destructive',
        onPress: async () => {
          await useAppStore.getState().repo?.deleteCustomList(l.id);
          useAppStore.getState().bumpData();
        },
      },
    ]);

  return (
    <Screen back title="Listas propias" subtitle="Entrena con tu propio material: números, palabras o frases.">
      {!loading && lists.length === 0 ? (
        <EmptyState
          icon="list"
          title="Sin listas todavía"
          body="Crea una lista y úsala en los ejercicios de números, palabras o frases. Cada ronda toma una parte de la lista."
        />
      ) : null}
      {KINDS.map((kind) => {
        const ofKind = lists.filter((l) => l.kind === kind);
        return (
          <Section
            key={kind}
            title={KIND_LABEL[kind].title}
            action={
              <T variant="small" tone="accent" onPress={() => router.push({ pathname: '/lists/edit', params: { kind } })} accessibilityRole="button">
                Nueva
              </T>
            }
          >
            {ofKind.length === 0 ? (
              <T variant="small" tone="faint">
                Ninguna lista de {KIND_LABEL[kind].title.toLowerCase()} ({KIND_LABEL[kind].empty}).
              </T>
            ) : (
              <View style={{ gap: SPACE.sm }}>
                {ofKind.map((l) => (
                  <Card
                    key={l.id}
                    onPress={() => router.push({ pathname: '/lists/edit', params: { id: l.id, kind } })}
                    accessibilityLabel={`Editar ${l.name}, ${l.items.length} elementos`}
                  >
                    <Row gap={SPACE.md}>
                      <View style={{ flex: 1 }}>
                        <T variant="bodyStrong" numberOfLines={1}>
                          {l.name}
                        </T>
                        <T variant="small" tone="muted" numberOfLines={1}>
                          {l.items.length} elementos · {l.items.slice(0, 4).join(kind === 'phrases' ? ' / ' : ', ')}
                        </T>
                        <T variant="small" tone="faint">
                          Editada el {shortDate(l.updatedAt)}
                        </T>
                      </View>
                      <Pressable
                        accessibilityRole="button"
                        accessibilityLabel={`Eliminar ${l.name}`}
                        hitSlop={8}
                        onPress={() => remove(l)}
                        style={{ padding: 6 }}
                      >
                        <Icon name="trash" size={20} color={t.textMuted} />
                      </Pressable>
                    </Row>
                    <Button
                      label="Entrenar con esta lista"
                      icon="play"
                      size="md"
                      variant="secondary"
                      style={{ marginTop: SPACE.md }}
                      onPress={() => router.push({ pathname: '/configure', params: { mode: 'free', type: defaultTypeFor(kind).id, listId: l.id } })}
                    />
                  </Card>
                ))}
              </View>
            )}
          </Section>
        );
      })}
    </Screen>
  );
}
