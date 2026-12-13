import { useLocalSearchParams } from 'expo-router';
import { ActivityIndicator, View } from 'react-native';
import { MODES } from '../../domain/catalog';
import { SessionReport, useSessionReport } from '../../features/results/SessionReport';
import { EmptyState, Screen } from '../../ui/components/primitives';
import { useTheme } from '../../ui/theme/ThemeContext';
import { SPACE } from '../../ui/theme/tokens';

export default function SessionDetailScreen() {
  const t = useTheme();
  const { id } = useLocalSearchParams<{ id: string }>();
  const { data, loading, error } = useSessionReport(typeof id === 'string' ? id : null);
  return (
    <Screen back title={data ? MODES[data.session.mode].title : 'Sesión'}>
      <View style={{ marginTop: SPACE.lg }}>
        {loading && !data ? (
          <ActivityIndicator color={t.accent} style={{ marginTop: SPACE.xxl }} />
        ) : data ? (
          <SessionReport data={data} />
        ) : (
          <EmptyState icon="info" title="Sesión no encontrada" body={error ?? 'Puede que se haya eliminado.'} />
        )}
      </View>
    </Screen>
  );
}
