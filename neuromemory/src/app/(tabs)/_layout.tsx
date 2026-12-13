import { Tabs } from 'expo-router/js-tabs';
import { Platform, StyleSheet } from 'react-native';
import { Icon, type IconName } from '../../ui/components/Icon';
import { useTheme } from '../../ui/theme/ThemeContext';
import { FONTS } from '../../ui/theme/tokens';

const TABS: Array<{ name: string; title: string; icon: IconName }> = [
  { name: 'home', title: 'Inicio', icon: 'home' },
  { name: 'train', title: 'Entrenar', icon: 'train' },
  { name: 'stats', title: 'Progreso', icon: 'stats' },
  { name: 'history', title: 'Historial', icon: 'history' },
  { name: 'profile', title: 'Perfil', icon: 'profile' },
];

export default function TabsLayout() {
  const t = useTheme();
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: t.accent,
        tabBarInactiveTintColor: t.textFaint,
        tabBarStyle: {
          backgroundColor: t.surface,
          borderTopColor: t.border,
          borderTopWidth: StyleSheet.hairlineWidth,
          // En web la altura por defecto recorta las etiquetas.
          ...(Platform.OS === 'web' ? { height: 64, paddingTop: 4, paddingBottom: 4 } : null),
        },
        tabBarLabelStyle: { fontFamily: FONTS.bodyMedium, fontSize: 11, lineHeight: 15, flexShrink: 0 },
        sceneStyle: { backgroundColor: t.bg },
      }}
    >
      {TABS.map((tab) => (
        <Tabs.Screen
          key={tab.name}
          name={tab.name}
          options={{
            title: tab.title,
            tabBarAccessibilityLabel: tab.title,
            tabBarIcon: ({ color }) => <Icon name={tab.icon} size={23} color={typeof color === 'string' ? color : undefined} />,
          }}
        />
      ))}
    </Tabs>
  );
}
