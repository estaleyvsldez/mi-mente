import { useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';
import { SafeAreaView } from 'react-native-safe-area-context';

import { api, engineName, errorText } from '../../api/client';
import type { LabInfo } from '../../api/types';
import { Backdrop } from '../../components/Ambient';
import { Icon } from '../../components/Icon';
import { Chip, Glass, GlowButton, NovaSays } from '../../components/ui';
import { LabWorkspace } from '../../features/lab/LabWorkspace';
import { C, S, T } from '../../theme';

const UPCOMING = [
  { name: 'Terminal Linux', engine: 'Ubuntu · bash', stage: 'Etapa 4' },
  { name: 'Administración DBA', engine: 'PostgreSQL · roles, backups', stage: 'Etapa 5' },
  { name: 'MySQL / MariaDB', engine: 'Motor independiente', stage: 'Etapa 6' },
  { name: 'MongoDB / Redis', engine: 'NoSQL', stage: 'Etapa 7' },
];

export default function Labs() {
  const [lab, setLab] = useState<LabInfo | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const open = async () => {
    setBusy(true);
    setErr(null);
    try {
      setLab(await api.createLab('retail'));
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1 }}>
      <Backdrop glowY={0.0} />
      <SafeAreaView edges={['top']} style={{ flex: 1 }}>
        <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
          <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
            <Text style={T.title}>Laboratorios</Text>
            <Text style={[T.small, { marginBottom: S.lg }]}>Bases de datos reales, aisladas solo para ti.</Text>

            {!lab ? (
              <Animated.View entering={FadeInDown.duration(360)}>
                <Glass accent={C.cyan} style={{ gap: S.md }}>
                  <View style={{ flexDirection: 'row', gap: S.sm, alignItems: 'center' }}>
                    <Icon name="lab" color={C.cyan} size={28} />
                    <View style={{ flex: 1 }}>
                      <Text style={T.heading}>Laboratorio libre · Global Retail</Text>
                      <Text style={T.label}>{engineName()} · tablas clientes, productos y pedidos</Text>
                    </View>
                  </View>
                  <NovaSays
                    size={52}
                    expression="explain"
                    text="Aquí practicas sin evaluación. Crea tablas, inserta, borra, crea índices… Si algo se rompe, lo restauras con un toque."
                  />
                  {err && <Text style={{ color: C.danger }}>{err}</Text>}
                  <GlowButton label="Abrir laboratorio" onPress={open} loading={busy} testID="open-lab" />
                </Glass>
              </Animated.View>
            ) : (
              <Animated.View entering={FadeInDown.duration(300)} style={{ gap: S.md }}>
                <View style={{ flexDirection: 'row', gap: S.sm, alignItems: 'center', flexWrap: 'wrap' }}>
                  <Chip label={`● ${lab.engine}`} color={C.success} filled />
                  <Chip label="retail" />
                  <Text style={T.label}>preparada en {lab.provision_ms} ms</Text>
                </View>
                <LabWorkspace labId={lab.id} initialSql={'SELECT *\nFROM clientes\nLIMIT 10;'} />
              </Animated.View>
            )}

            <Text style={[T.heading, { marginTop: S.xxl, marginBottom: S.md }]}>Próximos laboratorios</Text>
            {UPCOMING.map((u) => (
              <Glass key={u.name} style={styles.up}>
                <Icon name="lock" color={C.dim} />
                <View style={{ flex: 1 }}>
                  <Text style={[T.body, { color: C.mist }]}>{u.name}</Text>
                  <Text style={T.label}>{u.engine}</Text>
                </View>
                <Chip label={u.stage} color={C.dim} />
              </Glass>
            ))}
            <Text style={[T.label, { marginTop: S.sm }]}>Aún no están construidos. Ver docs/GAME_DESIGN_2.md §13.</Text>
          </ScrollView>
        </KeyboardAvoidingView>
      </SafeAreaView>
    </View>
  );
}

const styles = StyleSheet.create({
  scroll: { padding: S.xl, paddingBottom: 60 },
  up: { flexDirection: 'row', alignItems: 'center', gap: S.md, marginBottom: S.sm, paddingVertical: S.md },
});
