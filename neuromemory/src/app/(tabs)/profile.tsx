import { router } from 'expo-router';
import { TextInput, View } from 'react-native';
import { ACHIEVEMENTS, type AchievementTier } from '../../domain/motivation/achievements';
import { computeStreak } from '../../domain/stats/aggregate';
import { formatDuration, shortDate } from '../../domain/stats/dates';
import { useAppStore } from '../../store/appStore';
import { Icon } from '../../ui/components/Icon';
import { Card, Divider, IconButton, ListRow, Metric, Row, Screen, Section, T } from '../../ui/components/primitives';
import { ProgressBar } from '../../ui/components/Progress';
import { useTheme } from '../../ui/theme/ThemeContext';
import { FONTS, RADIUS, SPACE, TYPE } from '../../ui/theme/tokens';
import { useRepoData } from '../../ui/useRepoData';

const TIER_LABEL: Record<AchievementTier, string> = { bronze: 'Bronce', silver: 'Plata', gold: 'Oro' };

export default function Profile() {
  const t = useTheme();
  const settings = useAppStore((s) => s.settings);
  const progress = useAppStore((s) => s.progress);
  const { data } = useRepoData(async (repo) => {
    const [rounds, sessions, unlocked, daily] = await Promise.all([repo.allRounds(), repo.allSessions(), repo.unlockedAchievements(), repo.dailyHistory()]);
    return { rounds, sessions, unlocked, daily, now: Date.now() };
  });
  const now = data?.now ?? 0;
  const ctx = data ? { rounds: data.rounds, sessions: data.sessions, progress, dailyCompleted: data.daily.length, now } : null;
  const streak = computeStreak(data?.rounds.map((r) => r.createdAt) ?? [], now);
  const first = data?.rounds[0]?.createdAt;
  const tierColor: Record<AchievementTier, string> = { bronze: '#C7814A', silver: t.textMuted, gold: t.accent };

  const saveName = (name: string) => {
    if (name.trim() !== settings.displayName) useAppStore.getState().updateSettings({ displayName: name });
  };

  return (
    <Screen title="Perfil" tabBarSpace right={<IconButton icon="settings" label="Ajustes" onPress={() => router.push('/settings')} />}>
      <Card style={{ marginTop: SPACE.lg }}>
        <Row gap={SPACE.md}>
          <View style={{ width: 56, height: 56, borderRadius: 28, backgroundColor: t.accentSoft, alignItems: 'center', justifyContent: 'center' }}>
            <T variant="heading" tone="accent">
              {(settings.displayName || 'N').charAt(0).toUpperCase()}
            </T>
          </View>
          <View style={{ flex: 1 }}>
            <T variant="caption" tone="muted">
              Nombre (solo en este dispositivo)
            </T>
            <TextInput
              key={settings.displayName}
              defaultValue={settings.displayName}
              onEndEditing={(e) => saveName(e.nativeEvent.text)}
              placeholder="Tu nombre"
              placeholderTextColor={t.textFaint}
              maxLength={40}
              returnKeyType="done"
              accessibilityLabel="Nombre"
              style={[TYPE.subheading, { color: t.text, fontFamily: FONTS.display, paddingVertical: 4 }]}
            />
          </View>
        </Row>
        <Divider />
        <Row gap={SPACE.md}>
          <Metric label="Sesiones" value={String(data?.sessions.filter((s) => s.status === 'completed').length ?? 0)} />
          <Metric label="Mejor racha" value={`${streak.longest} d`} />
          <Metric label="Tiempo" value={formatDuration(data?.rounds.reduce((a, r) => a + r.durationMs, 0) ?? 0)} />
        </Row>
        {first ? (
          <T variant="small" tone="faint" style={{ marginTop: SPACE.md }}>
            Entrenando desde el {shortDate(first)}.
          </T>
        ) : null}
      </Card>

      <Section title={`Logros · ${data?.unlocked.size ?? 0} de ${ACHIEVEMENTS.length}`}>
        <View style={{ gap: SPACE.sm }}>
          {ACHIEVEMENTS.map((a) => {
            const unlockedAt = data?.unlocked.get(a.id);
            const m = ctx ? a.measure(ctx) : { current: 0, target: 1 };
            const fraction = unlockedAt ? 1 : Math.min(1, m.current / m.target);
            const color = tierColor[a.tier];
            return (
              <Card
                key={a.id}
                accessibilityLabel={`${a.title}, ${TIER_LABEL[a.tier]}. ${a.description} ${unlockedAt ? 'Desbloqueado.' : `Progreso ${Math.min(m.current, m.target)} de ${m.target}.`}`}
              >
                <Row gap={SPACE.md}>
                  <View
                    style={{
                      width: 44,
                      height: 44,
                      borderRadius: RADIUS.md,
                      alignItems: 'center',
                      justifyContent: 'center',
                      backgroundColor: unlockedAt ? t.surfaceAlt : 'transparent',
                      borderWidth: 1.5,
                      borderColor: unlockedAt ? color : t.border,
                    }}
                  >
                    <Icon name={unlockedAt ? 'trophy' : 'lock'} size={22} color={unlockedAt ? color : t.textFaint} />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Row gap={SPACE.sm}>
                      <T variant="bodyStrong" tone={unlockedAt ? 'default' : 'muted'} style={{ flexShrink: 1 }}>
                        {a.title}
                      </T>
                      <T variant="caption" style={{ color }}>
                        {TIER_LABEL[a.tier]}
                      </T>
                    </Row>
                    <T variant="small" tone="muted">
                      {a.description}
                    </T>
                    {unlockedAt ? (
                      <T variant="small" tone="faint" style={{ marginTop: 2 }}>
                        Desbloqueado el {shortDate(unlockedAt)}
                      </T>
                    ) : (
                      <View style={{ marginTop: 6 }}>
                        <ProgressBar value={fraction} color={color} height={4} />
                        <T variant="small" tone="faint" style={{ marginTop: 2 }}>
                          {Math.min(m.current, m.target)} / {m.target}
                        </T>
                      </View>
                    )}
                  </View>
                </Row>
              </Card>
            );
          })}
        </View>
      </Section>

      <Section title="Más">
        <Card style={{ paddingVertical: SPACE.xs }}>
          <ListRow
            title="Listas propias"
            subtitle="Tus números, palabras y frases para entrenar"
            left={<Icon name="list" color={t.textMuted} />}
            onPress={() => router.push('/lists')}
          />
          <Divider />
          <ListRow
            title="Ajustes"
            subtitle="Tema, sonidos, objetivos y datos"
            left={<Icon name="settings" color={t.textMuted} />}
            onPress={() => router.push('/settings')}
          />
        </Card>
      </Section>
    </Screen>
  );
}
