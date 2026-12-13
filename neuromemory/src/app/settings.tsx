import { File, Paths } from 'expo-file-system';
import { router } from 'expo-router';
import * as Sharing from 'expo-sharing';
import { useState } from 'react';
import { Alert, View } from 'react-native';
import { CATEGORIES } from '../domain/catalog';
import { CATEGORY_IDS } from '../domain/core/types';
import { DEFAULT_SETTINGS, type ThemePreference } from '../domain/settings';
import { dayKey } from '../domain/stats/dates';
import { useAppStore } from '../store/appStore';
import { useSessionStore } from '../store/sessionStore';
import { Icon } from '../ui/components/Icon';
import { Button, Card, Divider, ListRow, Screen, Section, Segmented, Stepper, T, ToggleRow } from '../ui/components/primitives';
import { useTheme } from '../ui/theme/ThemeContext';
import { SPACE } from '../ui/theme/tokens';

export default function SettingsScreen() {
  const t = useTheme();
  const settings = useAppStore((s) => s.settings);
  const progress = useAppStore((s) => s.progress);
  const update = useAppStore((s) => s.updateSettings);
  const [exporting, setExporting] = useState(false);

  const exportData = async () => {
    const repo = useAppStore.getState().repo;
    if (!repo) return;
    setExporting(true);
    try {
      const data = await repo.exportAll();
      const file = new File(Paths.cache, `neuromemory-${dayKey(Date.now())}.json`);
      if (file.exists) file.delete();
      file.create();
      await file.write(JSON.stringify(data, null, 2));
      if (await Sharing.isAvailableAsync()) {
        await Sharing.shareAsync(file.uri, { mimeType: 'application/json', UTI: 'public.json', dialogTitle: 'Exportar datos de NeuroMemory' });
      } else {
        Alert.alert('Exportación creada', `No hay ningún destino para compartir disponible. El archivo está en ${file.uri}`);
      }
    } catch (e) {
      Alert.alert('No se pudo exportar', e instanceof Error ? e.message : String(e));
    } finally {
      setExporting(false);
    }
  };

  const resetCategory = () => {
    const trained = CATEGORY_IDS.filter((c) => progress[c]);
    if (!trained.length) {
      Alert.alert('Sin niveles guardados', 'Todas las categorías están en el nivel inicial.');
      return;
    }
    Alert.alert('Reiniciar nivel', 'Elige la categoría cuyo nivel adaptativo quieres devolver al nivel 1. El historial no se borra.', [
      ...trained.map((c) => ({
        text: `${CATEGORIES[c].title} (nivel ${progress[c]?.level ?? 1})`,
        onPress: async () => {
          await useAppStore.getState().repo?.resetProgress(c);
          await useAppStore.getState().reloadProgress();
          useAppStore.getState().bumpData();
        },
      })),
      { text: 'Cancelar', style: 'cancel' as const },
    ]);
  };

  const deleteEverything = () => {
    Alert.alert(
      '¿Borrar todos los datos?',
      'Se eliminarán el historial, las estadísticas, los niveles, los logros, las listas propias y los ajustes de este dispositivo. No se puede deshacer.',
      [
        { text: 'Cancelar', style: 'cancel' },
        {
          text: 'Borrar todo',
          style: 'destructive',
          onPress: async () => {
            const app = useAppStore.getState();
            if (!app.repo) return;
            try {
              await app.repo.deleteAll();
              useSessionStore.getState().clear();
              await app.updateSettings({ ...DEFAULT_SETTINGS });
              await app.reloadProgress();
              app.bumpData();
              router.dismissAll();
              router.replace('/welcome');
            } catch (e) {
              Alert.alert('No se pudieron borrar los datos', e instanceof Error ? e.message : String(e));
            }
          },
        },
      ],
    );
  };

  return (
    <Screen back title="Ajustes">
      <Section title="Apariencia" style={{ marginTop: SPACE.sm }}>
        <Card>
          <T variant="small" tone="muted" style={{ marginBottom: SPACE.sm }}>
            Tema
          </T>
          <Segmented<ThemePreference>
            label="Tema"
            value={settings.theme}
            onChange={(theme) => update({ theme })}
            options={[
              { value: 'system', label: 'Sistema' },
              { value: 'light', label: 'Claro' },
              { value: 'dark', label: 'Oscuro' },
            ]}
          />
          <Divider />
          <ToggleRow
            label="Animaciones"
            hint="Transiciones y efectos. Se desactivan también si el sistema pide reducir movimiento."
            value={settings.animations}
            onChange={(animations) => update({ animations })}
          />
        </Card>
      </Section>

      <Section title="Sonido y vibración">
        <Card>
          <ToggleRow
            label="Sonidos"
            hint="Aviso al presentar elementos y al terminar cada ronda."
            value={settings.sounds}
            onChange={(sounds) => update({ sounds })}
          />
          <Divider />
          <ToggleRow label="Vibración" hint="Respuesta háptica al tocar y al corregir." value={settings.haptics} onChange={(haptics) => update({ haptics })} />
        </Card>
      </Section>

      <Section title="Entrenamiento">
        <Card>
          <ToggleRow
            label="Velocidad automática"
            hint="Ajusta el tiempo de exposición según tu precisión, por separado del nivel. Valor por defecto al configurar una sesión."
            value={settings.autoSpeed}
            onChange={(autoSpeed) => update({ autoSpeed })}
          />
          <Divider />
          <Stepper label="Rondas por sesión (libre)" value={settings.defaultRounds} min={1} max={30} onChange={(defaultRounds) => update({ defaultRounds })} />
        </Card>
      </Section>

      <Section title="Objetivo diario">
        <Card>
          <Stepper label="Rondas al día" value={settings.dailyGoalRounds} min={1} max={50} onChange={(dailyGoalRounds) => update({ dailyGoalRounds })} />
          <Divider />
          <Stepper
            label="Minutos al día"
            value={settings.dailyGoalMinutes}
            min={0}
            max={120}
            step={5}
            format={(v) => `${v} min`}
            onChange={(dailyGoalMinutes) => update({ dailyGoalMinutes })}
          />
        </Card>
      </Section>

      <Section title="Tus datos">
        <Card style={{ paddingVertical: SPACE.xs }}>
          <ListRow
            title="Listas propias"
            subtitle="Crear y editar tus listas"
            left={<Icon name="list" color={t.textMuted} />}
            onPress={() => router.push('/lists')}
          />
          <Divider />
          <ListRow
            title="Reiniciar nivel de una categoría"
            subtitle="Vuelve al nivel 1 sin borrar el historial"
            left={<Icon name="refresh" color={t.textMuted} />}
            onPress={resetCategory}
          />
        </Card>
        <View style={{ gap: SPACE.sm, marginTop: SPACE.md }}>
          <Button label="Exportar datos (JSON)" icon="download" variant="secondary" loading={exporting} onPress={exportData} />
          <Button label="Borrar todos los datos" icon="trash" variant="danger" onPress={deleteEverything} />
        </View>
        <T variant="small" tone="faint" style={{ marginTop: SPACE.md }}>
          Todos tus datos se guardan únicamente en este iPhone, en una base de datos local. NeuroMemory no envía información a ningún servidor ni necesita
          conexión.
        </T>
      </Section>

      <T variant="small" tone="faint" style={{ marginTop: SPACE.xl, textAlign: 'center' }}>
        NeuroMemory es una herramienta de práctica. Sus puntuaciones no son mediciones clínicas.
      </T>
    </Screen>
  );
}
