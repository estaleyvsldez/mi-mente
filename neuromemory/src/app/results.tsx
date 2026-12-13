import { Redirect, router } from 'expo-router';
import { ActivityIndicator, View } from 'react-native';
import { SessionReport, useSessionReport } from '../features/results/SessionReport';
import { launchSession } from '../features/session/launch';
import { useSessionStore } from '../store/sessionStore';
import { Button, Row, Screen } from '../ui/components/primitives';
import { useTheme } from '../ui/theme/ThemeContext';
import { SPACE } from '../ui/theme/tokens';

/** Resultados de la sesión que acaba de terminar. */
export default function ResultsScreen() {
  const t = useTheme();
  const runtime = useSessionStore((s) => s.runtime);
  const sessionId = runtime?.sessionId ?? null;
  const { data, loading } = useSessionReport(sessionId);
  if (!runtime) return <Redirect href="/home" />;
  const config = runtime.config;

  const close = () => {
    useSessionStore.getState().clear();
    router.replace('/home');
  };
  const again = () => {
    // Misma configuración con una semilla nueva: mismos parámetros, contenido distinto.
    launchSession({ ...config, seed: Date.now() >>> 0 });
  };

  return (
    <Screen
      title="Resultados"
      footer={
        <Row gap={SPACE.sm}>
          <Button label="Inicio" variant="secondary" icon="home" onPress={close} style={{ flex: 1 }} />
          {config.mode !== 'daily' ? <Button label="Repetir" icon="refresh" onPress={again} style={{ flex: 1 }} /> : null}
        </Row>
      }
    >
      <View style={{ marginTop: SPACE.lg }}>
        {loading && !data ? <ActivityIndicator color={t.accent} style={{ marginTop: SPACE.xxl }} /> : data ? <SessionReport data={data} /> : null}
      </View>
    </Screen>
  );
}
