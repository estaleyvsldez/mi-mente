import { router } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, TextInput, View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { CATEGORY_IDS } from '../domain/core/types';
import { useAppStore } from '../store/appStore';
import { CategoryGlyph } from '../ui/components/CategoryGlyph';
import { Icon, Logo, type IconName } from '../ui/components/Icon';
import { Button, Row, T } from '../ui/components/primitives';
import { useAnimationsEnabled } from '../ui/components/Progress';
import { useTheme } from '../ui/theme/ThemeContext';
import { FONTS, RADIUS, SPACE } from '../ui/theme/tokens';

const POINTS: Array<{ icon: IconName; title: string; body: string }> = [
  { icon: 'eye', title: 'Tú controlas la exposición', body: 'De 0,2 a 5 segundos por elemento, o velocidad automática según tu rendimiento.' },
  { icon: 'target', title: 'Dificultad que se adapta', body: 'Cada categoría progresa por separado según tu precisión y su consistencia.' },
  { icon: 'stats', title: 'Tu evolución, en datos', body: 'Historial completo, gráficas semanales y mensuales y comparación con intentos anteriores.' },
];

export default function Welcome() {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  const animations = useAnimationsEnabled();
  const updateSettings = useAppStore((s) => s.updateSettings);
  const [step, setStep] = useState(0);
  const [name, setName] = useState('');
  const enter = (i: number) => (animations ? FadeInDown.delay(i * 90).duration(450) : undefined);

  const finish = async () => {
    await updateSettings({ onboarded: true, displayName: name.trim() });
    router.replace('/home');
  };

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1, backgroundColor: t.bg }}>
      <ScrollView
        key={step}
        style={{ flex: 1 }}
        contentContainerStyle={{ flexGrow: 1, paddingTop: insets.top + SPACE.xxl, paddingHorizontal: SPACE.xl, paddingBottom: SPACE.xl }}
        keyboardShouldPersistTaps="handled"
      >
        {step === 0 ? (
          <View key="s0">
            <Animated.View entering={enter(0)}>
              <Logo size={64} />
            </Animated.View>
            <Animated.View entering={enter(1)} style={{ marginTop: SPACE.xxl }}>
              <T variant="hero">NeuroMemory</T>
              <T variant="heading" tone="muted" style={{ marginTop: SPACE.sm, fontFamily: FONTS.displayMedium }}>
                Entrenamiento de memoria con método.
              </T>
            </Animated.View>
            <Animated.View entering={enter(2)} style={{ flexDirection: 'row', flexWrap: 'wrap', gap: SPACE.sm, marginTop: SPACE.xxl }}>
              {CATEGORY_IDS.map((c) => (
                <View
                  key={c}
                  style={{
                    width: 52,
                    height: 52,
                    borderRadius: RADIUS.md,
                    backgroundColor: t.surface,
                    borderWidth: 1,
                    borderColor: t.border,
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <CategoryGlyph category={c} size={26} />
                </View>
              ))}
            </Animated.View>
            <Animated.View entering={enter(3)} style={{ marginTop: SPACE.xl }}>
              <T tone="muted">
                Números, colores, imágenes, palabras, textos, animales y objetos, memoria espacial y mixta. Nueve modos de entrenamiento. Todo funciona sin
                conexión.
              </T>
            </Animated.View>
          </View>
        ) : null}

        {step === 1 ? (
          <View key="s1">
            <T variant="title">Cómo funciona</T>
            <View style={{ gap: SPACE.xl, marginTop: SPACE.xxl }}>
              {POINTS.map((p, i) => (
                <Animated.View key={p.title} entering={enter(i)}>
                  <Row gap={SPACE.lg} style={{ alignItems: 'flex-start' }}>
                    <View style={{ width: 44, height: 44, borderRadius: 22, backgroundColor: t.accentSoft, alignItems: 'center', justifyContent: 'center' }}>
                      <Icon name={p.icon} color={t.accent} />
                    </View>
                    <View style={{ flex: 1 }}>
                      <T variant="subheading">{p.title}</T>
                      <T tone="muted" style={{ marginTop: 2 }}>
                        {p.body}
                      </T>
                    </View>
                  </Row>
                </Animated.View>
              ))}
            </View>
          </View>
        ) : null}

        {step === 2 ? (
          <View key="s2">
            <T variant="title">¿Cómo te llamamos?</T>
            <T tone="muted" style={{ marginTop: SPACE.sm }}>
              Opcional. Se guarda solo en este iPhone.
            </T>
            <TextInput
              value={name}
              onChangeText={setName}
              placeholder="Tu nombre"
              placeholderTextColor={t.textFaint}
              maxLength={40}
              autoFocus
              returnKeyType="done"
              onSubmitEditing={finish}
              accessibilityLabel="Tu nombre"
              style={{
                marginTop: SPACE.xl,
                height: 56,
                borderRadius: RADIUS.md,
                borderWidth: 1,
                borderColor: t.border,
                backgroundColor: t.surface,
                color: t.text,
                paddingHorizontal: SPACE.lg,
                fontSize: 18,
                fontFamily: FONTS.bodyMedium,
              }}
            />
            <View
              style={{
                marginTop: SPACE.xl,
                padding: SPACE.lg,
                borderRadius: RADIUS.md,
                backgroundColor: t.surface,
                borderWidth: 1,
                borderColor: t.border,
                flexDirection: 'row',
                gap: SPACE.md,
              }}
            >
              <Icon name="info" color={t.ion} />
              <T variant="small" tone="muted" style={{ flex: 1 }}>
                Las puntuaciones de NeuroMemory sirven para seguir tu práctica. No son una medida clínica de la inteligencia ni de la capacidad cerebral.
              </T>
            </View>
          </View>
        ) : null}
      </ScrollView>
      <View style={{ paddingHorizontal: SPACE.xl, paddingTop: SPACE.md, paddingBottom: insets.bottom + SPACE.lg, backgroundColor: t.bg }}>
        {step === 0 ? (
          <Button label="Continuar" onPress={() => setStep(1)} />
        ) : (
          <Row gap={SPACE.md}>
            <Button label="Atrás" variant="ghost" onPress={() => setStep(step - 1)} style={{ flex: 1 }} />
            {step === 1 ? (
              <Button label="Continuar" onPress={() => setStep(2)} style={{ flex: 2 }} />
            ) : (
              <Button label="Empezar" icon="play" onPress={finish} style={{ flex: 2 }} />
            )}
          </Row>
        )}
        <Row gap={6} style={{ justifyContent: 'center', marginTop: SPACE.md }}>
          {[0, 1, 2].map((i) => (
            <View key={i} style={{ width: i === step ? 20 : 6, height: 6, borderRadius: 3, backgroundColor: i === step ? t.accent : t.borderStrong }} />
          ))}
        </Row>
      </View>
    </KeyboardAvoidingView>
  );
}
