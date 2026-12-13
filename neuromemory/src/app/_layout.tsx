// Importación por peso: solo se empaquetan las seis fuentes que usa la app.
import { Inter_400Regular } from '@expo-google-fonts/inter/400Regular';
import { Inter_500Medium } from '@expo-google-fonts/inter/500Medium';
import { Inter_600SemiBold } from '@expo-google-fonts/inter/600SemiBold';
import { SpaceGrotesk_500Medium } from '@expo-google-fonts/space-grotesk/500Medium';
import { SpaceGrotesk_600SemiBold } from '@expo-google-fonts/space-grotesk/600SemiBold';
import { SpaceGrotesk_700Bold } from '@expo-google-fonts/space-grotesk/700Bold';
import { useFonts } from 'expo-font';
import { Stack } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import * as SystemUI from 'expo-system-ui';
import { useEffect, type ReactNode } from 'react';
import { Platform, StyleSheet, View } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { openRepository } from '../data/database';
import { useAppStore } from '../store/appStore';
import { Button, T } from '../ui/components/primitives';
import { ThemeProvider, useTheme } from '../ui/theme/ThemeContext';
import { SPACE } from '../ui/theme/tokens';

SplashScreen.preventAutoHideAsync().catch(() => undefined);

function Navigator() {
  const t = useTheme();
  useEffect(() => {
    SystemUI.setBackgroundColorAsync(t.bg).catch(() => undefined);
  }, [t.bg]);
  return (
    <>
      <StatusBar style={t.scheme === 'dark' ? 'light' : 'dark'} />
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: t.bg }, animation: 'default' }}>
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="welcome" options={{ animation: 'fade' }} />
        <Stack.Screen name="session" options={{ gestureEnabled: false, animation: 'fade_from_bottom', presentation: 'fullScreenModal' }} />
        <Stack.Screen name="results" options={{ gestureEnabled: false, animation: 'fade' }} />
      </Stack>
    </>
  );
}

/** En web (navegador o artefacto) la app se muestra en una columna con ancho de teléfono. */
function WebFrame({ children }: { children: ReactNode }) {
  const t = useTheme();
  if (Platform.OS !== 'web') return <>{children}</>;
  return (
    <View style={{ flex: 1, backgroundColor: t.surfaceAlt, alignItems: 'center' }}>
      <View
        style={{
          flex: 1,
          width: '100%',
          maxWidth: 480,
          overflow: 'hidden',
          backgroundColor: t.bg,
          borderLeftWidth: StyleSheet.hairlineWidth,
          borderRightWidth: StyleSheet.hairlineWidth,
          borderColor: t.border,
        }}
      >
        {children}
      </View>
    </View>
  );
}

function StartupError({ message, onRetry }: { message: string; onRetry: () => void }) {
  const t = useTheme();
  return (
    <View style={{ flex: 1, backgroundColor: t.bg, justifyContent: 'center', padding: SPACE.xl, gap: SPACE.lg }}>
      <T variant="title">No se pudo abrir tus datos</T>
      <T tone="muted">{message}</T>
      <Button label="Reintentar" onPress={onRetry} />
    </View>
  );
}

export default function RootLayout() {
  const [fontsLoaded, fontError] = useFonts({
    Inter_400Regular,
    Inter_500Medium,
    Inter_600SemiBold,
    SpaceGrotesk_500Medium,
    SpaceGrotesk_600SemiBold,
    SpaceGrotesk_700Bold,
  });
  const ready = useAppStore((s) => s.ready);
  const error = useAppStore((s) => s.error);
  const init = useAppStore((s) => s.init);

  useEffect(() => {
    init(openRepository);
  }, [init]);

  const uiReady = (fontsLoaded || !!fontError) && (ready || !!error);
  useEffect(() => {
    if (uiReady) SplashScreen.hideAsync().catch(() => undefined);
  }, [uiReady]);

  if (!uiReady) return null;
  return (
    <GestureHandlerRootView style={{ flex: 1 }}>
      <SafeAreaProvider>
        <ThemeProvider>
          <WebFrame>{error ? <StartupError message={error} onRetry={() => init(openRepository)} /> : <Navigator />}</WebFrame>
        </ThemeProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}
