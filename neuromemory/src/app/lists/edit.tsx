import { router, useLocalSearchParams } from 'expo-router';
import { useMemo, useState } from 'react';
import { TextInput, View } from 'react-native';
import { CUSTOM_LIST_LIMITS, parseListInput, validateCustomList, type CustomListKind } from '../../domain/settings';
import { useAppStore } from '../../store/appStore';
import { Button, Card, Pill, Screen, Segmented, T } from '../../ui/components/primitives';
import { useTheme } from '../../ui/theme/ThemeContext';
import { FONTS, RADIUS, SPACE, TYPE } from '../../ui/theme/tokens';
import { useRepoData } from '../../ui/useRepoData';

const KINDS: CustomListKind[] = ['numbers', 'words', 'phrases'];
const HELP: Record<CustomListKind, { hint: string; placeholder: string; joiner: string }> = {
  numbers: { hint: 'Separa los números con espacios, comas o saltos de línea. Solo enteros sin signo.', placeholder: '3 14 159 2653 58979 …', joiner: ' ' },
  words: { hint: 'Separa las palabras con comas o saltos de línea.', placeholder: 'faro, brújula, ancla …', joiner: ', ' },
  phrases: { hint: 'Una frase por línea, de al menos tres palabras.', placeholder: 'La memoria es el diario que todos llevamos con nosotros.', joiner: '\n' },
};

export default function EditList() {
  const t = useTheme();
  const params = useLocalSearchParams<{ id?: string; kind?: string }>();
  const id = typeof params.id === 'string' ? params.id : undefined;
  const [kind, setKind] = useState<CustomListKind>(KINDS.includes(params.kind as CustomListKind) ? (params.kind as CustomListKind) : 'numbers');
  const [name, setName] = useState('');
  const [text, setText] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [touched, setTouched] = useState(false);
  const { data: existing } = useRepoData((repo) => (id ? repo.getCustomList(id) : Promise.resolve(null)), [id]);
  const [loaded, setLoaded] = useState(false);

  // Al cargar la lista existente, se rellena el formulario una sola vez.
  if (existing && !loaded) {
    setLoaded(true);
    setKind(existing.kind);
    setName(existing.name);
    setText(existing.items.join(HELP[existing.kind].joiner));
  }

  const items = useMemo(() => parseListInput(kind, text), [kind, text]);
  const validation = validateCustomList(kind, name, items);

  const save = async () => {
    setTouched(true);
    if (!validation.ok) return;
    const repo = useAppStore.getState().repo;
    if (!repo) return;
    setSaving(true);
    setError(null);
    try {
      await repo.saveCustomList({ id, name, kind, items: validation.items });
      useAppStore.getState().bumpData();
      router.back();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const inputStyle = [
    TYPE.body,
    {
      color: t.text,
      backgroundColor: t.surfaceAlt,
      borderRadius: RADIUS.md,
      paddingHorizontal: SPACE.md,
      paddingVertical: SPACE.md,
      borderWidth: 1,
      borderColor: t.border,
    },
  ];

  return (
    <Screen
      back
      title={id ? 'Editar lista' : 'Nueva lista'}
      footer={<Button label="Guardar lista" icon="save" loading={saving} disabled={touched && !validation.ok} onPress={save} />}
    >
      <View style={{ gap: SPACE.lg, marginTop: SPACE.lg }}>
        {!id ? (
          <Segmented<CustomListKind>
            label="Tipo de lista"
            value={kind}
            onChange={setKind}
            options={[
              { value: 'numbers', label: 'Números' },
              { value: 'words', label: 'Palabras' },
              { value: 'phrases', label: 'Frases' },
            ]}
          />
        ) : null}
        <View style={{ gap: SPACE.xs }}>
          <T variant="caption" tone="muted">
            Nombre
          </T>
          <TextInput
            value={name}
            onChangeText={setName}
            placeholder="Mi lista"
            placeholderTextColor={t.textFaint}
            maxLength={CUSTOM_LIST_LIMITS.maxNameLength}
            accessibilityLabel="Nombre de la lista"
            style={[inputStyle, { fontFamily: FONTS.bodyMedium }]}
          />
        </View>
        <View style={{ gap: SPACE.xs }}>
          <T variant="caption" tone="muted">
            Elementos
          </T>
          <T variant="small" tone="faint">
            {HELP[kind].hint}
          </T>
          <TextInput
            value={text}
            onChangeText={setText}
            placeholder={HELP[kind].placeholder}
            placeholderTextColor={t.textFaint}
            multiline
            autoCapitalize="none"
            autoCorrect={kind === 'phrases'}
            keyboardType={kind === 'numbers' ? 'numbers-and-punctuation' : 'default'}
            accessibilityLabel="Elementos de la lista"
            style={[inputStyle, { minHeight: 160, textAlignVertical: 'top' }]}
          />
        </View>
        <Card>
          <T variant="bodyStrong">
            {items.length} elemento{items.length === 1 ? '' : 's'}
            <T tone="muted">{` (mín. ${CUSTOM_LIST_LIMITS.minItems}, máx. ${CUSTOM_LIST_LIMITS.maxItems})`}</T>
          </T>
          {items.length ? (
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: SPACE.sm }}>
              {items.slice(0, 24).map((it, i) => (
                <Pill key={`${i}-${it}`} label={it.length > 28 ? `${it.slice(0, 27)}…` : it} />
              ))}
              {items.length > 24 ? <Pill label={`+${items.length - 24}`} tone="ion" /> : null}
            </View>
          ) : null}
          {(touched || items.length > 0) && !validation.ok
            ? validation.errors.map((e) => (
                <T key={e} variant="small" tone="danger" style={{ marginTop: SPACE.sm }}>
                  {e}
                </T>
              ))
            : null}
          {error ? (
            <T variant="small" tone="danger" style={{ marginTop: SPACE.sm }}>
              {error}
            </T>
          ) : null}
        </Card>
      </View>
    </Screen>
  );
}
