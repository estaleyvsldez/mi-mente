import { useRouter } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import Animated, { FadeInDown, FadeInUp } from 'react-native-reanimated';
import { SafeAreaView } from 'react-native-safe-area-context';

import { api, errorText } from '../api/client';
import { DEMO } from '../api/demo/local';
import { Backdrop, Particles } from '../components/Ambient';
import { Logo } from '../components/Logo';
import { Glass, GlowButton, NovaSays } from '../components/ui';
import { useSession } from '../state/session';
import { C, S, T } from '../theme';

type Mode = 'guest' | 'login' | 'register';

export default function Login() {
  const router = useRouter();
  const { signIn } = useSession();
  const [mode, setMode] = useState<Mode>('guest');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const submit = async () => {
    setErr(null);
    if (mode !== 'login' && !name.trim()) return setErr('Dime cómo quieres que te llame.');
    if (mode !== 'guest' && password.length < 8 && mode === 'register') return setErr('La contraseña necesita al menos 8 caracteres.');
    setBusy(true);
    try {
      const t =
        mode === 'guest' ? await api.guest(name.trim()) : mode === 'login' ? await api.login(email.trim(), password) : await api.register(email.trim(), password, name.trim());
      await signIn(t);
      const me = await api.me();
      router.replace(me.user.onboarded ? '/hq' : '/onboarding');
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const greeting =
    mode === 'guest'
      ? 'Bienvenido al centro de ingeniería. ¿Cómo te llamas? Puedes empezar sin cuenta y guardarla después.'
      : mode === 'login'
        ? 'Qué bien verte de nuevo. Tu progreso te está esperando.'
        : 'Crea tu cuenta y tu progreso quedará guardado en cualquier dispositivo.';

  return (
    <View style={{ flex: 1 }}>
      <Backdrop glowY={0.12} />
      <Particles count={8} />
      <SafeAreaView style={{ flex: 1 }}>
        <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
          <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
            <Animated.View entering={FadeInUp.duration(500)}>
              <Logo size={64} />
            </Animated.View>
            <Animated.View entering={FadeInDown.delay(150).duration(450)} style={{ marginTop: S.xl }}>
              <NovaSays key={mode} text={greeting} expression="happy" size={60} />
            </Animated.View>

            <Animated.View entering={FadeInDown.delay(300).duration(450)}>
              <Glass style={{ marginTop: S.lg, gap: S.md }}>
                <View style={styles.seg} accessibilityRole="tablist">
                  {(
                    [
                      ['guest', 'Empezar'],
                      ['login', 'Entrar'],
                      ['register', 'Crear cuenta'],
                    ] as [Mode, string][]
                  ).map(([m, l]) => (
                    <Pressable key={m} onPress={() => (setMode(m), setErr(null))} style={[styles.segBtn, mode === m && styles.segOn]} accessibilityRole="tab" accessibilityState={{ selected: mode === m }} testID={`mode-${m}`}>
                      <Text style={[styles.segText, mode === m && { color: C.void }]}>{l}</Text>
                    </Pressable>
                  ))}
                </View>

                {mode !== 'login' && (
                  <Field label="Tu nombre" value={name} onChange={setName} placeholder="Ej.: Alex" testID="name" autoComplete="name" />
                )}
                {mode !== 'guest' && (
                  <>
                    <Field label="Email" value={email} onChange={setEmail} placeholder="tu@email.com" keyboard="email-address" testID="email" autoComplete="email" />
                    <Field label="Contraseña" value={password} onChange={setPassword} placeholder="Mínimo 8 caracteres" secure testID="password" autoComplete={mode === 'login' ? 'password' : 'new-password'} />
                  </>
                )}
                {err && (
                  <Text style={styles.err} accessibilityLiveRegion="polite">
                    {err}
                  </Text>
                )}
                <GlowButton
                  label={mode === 'guest' ? 'Entrar al centro' : mode === 'login' ? 'Entrar' : 'Crear cuenta'}
                  onPress={submit}
                  loading={busy}
                  testID="submit"
                />
                {mode === 'guest' && (
                  <Text style={[T.label, { textAlign: 'center' }]}>
                    {DEMO
                      ? 'Versión de demostración: un motor SQL real funcionando dentro de tu navegador (PostgreSQL, o SQLite si esta página no puede descargarlo). Tu progreso se guarda solo en este dispositivo.'
                      : 'Modo invitado: tu progreso se guarda en el servidor y puedes convertirlo en cuenta desde tu perfil.'}
                  </Text>
                )}
              </Glass>
            </Animated.View>
          </ScrollView>
        </KeyboardAvoidingView>
      </SafeAreaView>
    </View>
  );
}

function Field(p: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  secure?: boolean;
  keyboard?: 'email-address' | 'default';
  testID?: string;
  autoComplete?: 'name' | 'email' | 'password' | 'new-password';
}) {
  const [focus, setFocus] = useState(false);
  return (
    <View style={{ gap: 6 }}>
      <Text style={T.label}>{p.label}</Text>
      <TextInput
        testID={p.testID}
        value={p.value}
        onChangeText={p.onChange}
        placeholder={p.placeholder}
        placeholderTextColor={C.dim}
        secureTextEntry={p.secure}
        keyboardType={p.keyboard ?? 'default'}
        autoCapitalize={p.keyboard === 'email-address' || p.secure ? 'none' : 'words'}
        autoCorrect={false}
        autoComplete={p.autoComplete}
        keyboardAppearance="dark"
        onFocus={() => setFocus(true)}
        onBlur={() => setFocus(false)}
        accessibilityLabel={p.label}
        style={[styles.input, focus && { borderColor: C.cyan }]}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  scroll: { padding: S.xl, paddingTop: S.xxl, flexGrow: 1 },
  seg: { flexDirection: 'row', backgroundColor: 'rgba(3,6,13,0.6)', borderRadius: 12, padding: 4, gap: 4 },
  segBtn: { flex: 1, minHeight: 40, borderRadius: 9, alignItems: 'center', justifyContent: 'center' },
  segOn: { backgroundColor: C.cyan },
  segText: { color: C.mist, fontWeight: '700', fontSize: 14 },
  input: { minHeight: 50, borderRadius: 12, borderWidth: 1, borderColor: C.edge, backgroundColor: 'rgba(3,6,13,0.6)', color: C.ice, paddingHorizontal: S.md, fontSize: 16 },
  err: { color: C.danger, fontSize: 14 },
});
