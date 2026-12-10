import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { Alert, Platform, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';
import { SafeAreaView } from 'react-native-safe-area-context';

import { api, errorText } from '../../api/client';
import { Backdrop } from '../../components/Ambient';
import { Icon } from '../../components/Icon';
import { Chip, Glass, GlowButton, Progress, SectionTitle } from '../../components/ui';
import { useSession } from '../../state/session';
import { C, S, T } from '../../theme';

export default function ProfileScreen() {
  const router = useRouter();
  const { profile, reload, signOut } = useSession();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useFocusEffect(
    useCallback(() => {
      reload();
    }, [reload]),
  );
  if (!profile) return <View style={{ flex: 1, backgroundColor: C.void }} />;
  const p = profile;

  const upgrade = async () => {
    setBusy(true);
    setMsg(null);
    try {
      await api.upgrade(email.trim(), password);
      await reload();
      setMsg({ ok: true, text: 'Cuenta guardada. Ya puedes entrar con tu email.' });
    } catch (e) {
      setMsg({ ok: false, text: errorText(e) });
    } finally {
      setBusy(false);
    }
  };

  const logout = async () => {
    await signOut();
    router.replace('/login');
  };

  const remove = () => {
    const doIt = async () => {
      try {
        await api.deleteMe();
      } finally {
        await signOut();
        router.replace('/login');
      }
    };
    const text = 'Se borrarán tu cuenta, tu progreso y tus laboratorios. No se puede deshacer.';
    if (Platform.OS === 'web') {
      if (globalThis.confirm?.(text)) doIt();
    } else {
      Alert.alert('¿Eliminar cuenta?', text, [
        { text: 'Cancelar', style: 'cancel' },
        { text: 'Eliminar', style: 'destructive', onPress: doIt },
      ]);
    }
  };

  return (
    <View style={{ flex: 1 }}>
      <Backdrop glowY={0.0} />
      <SafeAreaView edges={['top']} style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
          <Text style={T.title}>{p.user.display_name}</Text>
          <Text style={[T.small, { color: C.cyan }]}>
            {p.rank.title} · Nivel {p.level} · {p.xp} XP
          </Text>

          {/* Stats */}
          <View style={styles.stats}>
            {(
              [
                ['Lecciones', p.stats.lessons_completed],
                ['Misiones', p.stats.missions_passed],
                ['Consultas', p.stats.queries],
                ['Pistas', p.stats.hints],
              ] as [string, number][]
            ).map(([l, v]) => (
              <Glass key={l} style={styles.stat}>
                <Text style={styles.statNum}>{v}</Text>
                <Text style={T.label}>{l}</Text>
              </Glass>
            ))}
          </View>

          {/* Competencies */}
          <SectionTitle right={<Text style={T.label}>meta {Math.round(p.mastery_threshold * 100)} %</Text>}>Dominio por competencia</SectionTitle>
          <Glass style={{ gap: S.lg }}>
            {p.competencies.map((c, i) => {
              const ok = c.p >= p.mastery_threshold && c.unassisted > 0;
              return (
                <Animated.View key={c.id} entering={FadeInDown.delay(i * 50)} style={{ gap: 6 }} testID={`comp-${c.id}`}>
                  <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
                    <Text style={[T.body, { fontSize: 15 }]}>{c.name}</Text>
                    <Text style={[T.label, { color: ok ? C.success : C.mist }]}>{Math.round(c.p * 100)} %</Text>
                  </View>
                  <Progress value={c.p} target={p.mastery_threshold} color={ok ? C.success : C.cyan} height={6} />
                </Animated.View>
              );
            })}
            <Text style={T.label}>
              El dominio sube con cada ejercicio resuelto y baja con los errores. Para dominar una competencia necesitas superar la línea del {Math.round(p.mastery_threshold * 100)} % y haberla resuelto al menos una vez sin pistas.
            </Text>
          </Glass>

          {/* Career ladder */}
          <SectionTitle>Carrera profesional</SectionTitle>
          <Glass style={{ gap: 2 }}>
            {p.ranks.map((r, i) => {
              const cur = i === p.rank.index;
              const done = i < p.rank.index;
              return (
                <View key={r.title} style={styles.rank}>
                  <View style={[styles.rankDot, { backgroundColor: cur ? C.cyan : done ? C.success : 'transparent', borderColor: cur ? C.cyan : done ? C.success : C.dim }]} />
                  <View style={{ flex: 1 }}>
                    <Text style={[T.body, { fontSize: 15, color: cur ? C.ice : done ? C.ice : C.mist, fontWeight: cur ? '800' : '500' }]}>{r.title}</Text>
                    {i > p.rank.index && <Text style={T.label}>{r.requirement}</Text>}
                  </View>
                  {cur && <Chip label="ACTUAL" filled />}
                </View>
              );
            })}
          </Glass>

          {/* Achievements */}
          <SectionTitle right={<Text style={T.label}>{p.achievements.filter((a) => a.unlocked_at).length} / {p.achievements.length}</Text>}>Logros</SectionTitle>
          <View style={styles.achGrid}>
            {p.achievements.map((a) => (
              <Glass key={a.code} style={[styles.ach, !a.unlocked_at && { opacity: 0.45 }]} accent={a.unlocked_at ? C.warning : undefined} testID={`ach-${a.code}`}>
                <Icon name={a.unlocked_at ? 'trophy' : 'lock'} color={a.unlocked_at ? C.warning : C.dim} />
                <Text style={[T.body, { fontSize: 14, fontWeight: '700' }]}>{a.title}</Text>
                <Text style={T.label}>{a.description}</Text>
              </Glass>
            ))}
          </View>

          {/* Account */}
          <SectionTitle>Cuenta</SectionTitle>
          {p.user.is_guest && (
            <Glass style={{ gap: S.md, marginBottom: S.md }}>
              <Text style={T.body}>Estás en modo invitado. Guarda tu progreso con un email y contraseña.</Text>
              <TextInput value={email} onChangeText={setEmail} placeholder="Email" placeholderTextColor={C.dim} autoCapitalize="none" keyboardType="email-address" keyboardAppearance="dark" style={styles.input} accessibilityLabel="Email" />
              <TextInput value={password} onChangeText={setPassword} placeholder="Contraseña (mín. 8)" placeholderTextColor={C.dim} secureTextEntry keyboardAppearance="dark" style={styles.input} accessibilityLabel="Contraseña" />
              {msg && <Text style={{ color: msg.ok ? C.success : C.danger }}>{msg.text}</Text>}
              <GlowButton label="Guardar mi progreso" onPress={upgrade} loading={busy} small />
            </Glass>
          )}
          <View style={{ gap: S.sm }}>
            <GlowButton label="Cerrar sesión" variant="secondary" onPress={logout} small testID="logout" />
            <GlowButton label="Eliminar cuenta y datos" variant="ghost" onPress={remove} small />
          </View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

const styles = StyleSheet.create({
  scroll: { padding: S.xl, paddingBottom: 60 },
  stats: { flexDirection: 'row', gap: S.sm, marginTop: S.lg },
  stat: { flex: 1, alignItems: 'center', paddingHorizontal: 4, paddingVertical: S.md },
  statNum: { color: C.ice, fontSize: 22, fontWeight: '900' },
  rank: { flexDirection: 'row', alignItems: 'center', gap: S.md, minHeight: 44, paddingVertical: 4 },
  rankDot: { width: 12, height: 12, borderRadius: 6, borderWidth: 2 },
  achGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: S.sm },
  ach: { width: '48.5%', gap: 4, minHeight: 116 },
  input: { minHeight: 48, borderRadius: 12, borderWidth: 1, borderColor: C.edge, backgroundColor: 'rgba(3,6,13,0.6)', color: C.ice, paddingHorizontal: S.md, fontSize: 16 },
});
