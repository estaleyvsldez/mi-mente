import { Redirect } from 'expo-router';
import { Tabs, type BottomTabBarProps } from 'expo-router/js-tabs';
import { LinearGradient } from 'expo-linear-gradient';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Animated, { useAnimatedStyle, withSpring } from 'react-native-reanimated';

import { Icon, type IconName } from '../../components/Icon';
import { haptic } from '../../components/ui';
import { useSession } from '../../state/session';
import { C, glow, M } from '../../theme';

const META: Record<string, { label: string; icon: IconName }> = {
  hq: { label: 'HQ', icon: 'hq' },
  map: { label: 'Mapa', icon: 'map' },
  labs: { label: 'Labs', icon: 'lab' },
  profile: { label: 'Perfil', icon: 'profile' },
};

function TabItem({ name, focused, onPress }: { name: string; focused: boolean; onPress: () => void }) {
  const m = META[name] ?? { label: name, icon: 'hq' as IconName };
  const pill = useAnimatedStyle(() => ({ opacity: withSpring(focused ? 1 : 0, M.spring), transform: [{ scale: withSpring(focused ? 1 : 0.6, M.spring) }] }));
  return (
    <Pressable
      onPress={onPress}
      style={styles.item}
      accessibilityRole="tab"
      accessibilityState={{ selected: focused }}
      accessibilityLabel={m.label}
      testID={`tab-${name}`}
    >
      <Animated.View style={[styles.pill, glow(C.cyan, 12, 0.5), pill]} />
      <Icon name={m.icon} color={focused ? C.cyan : C.mist} size={22} />
      <Text style={[styles.label, { color: focused ? C.ice : C.mist }]}>{m.label}</Text>
    </Pressable>
  );
}

/** Custom glass tab bar: four destinations, always visible, ≥44 pt targets (GAME_DESIGN_2 §4). */
function TabBar({ state, navigateToTab, insets }: BottomTabBarProps) {
  return (
    <View style={[styles.bar, { paddingBottom: Math.max(insets.bottom, 10) }]}>
      <LinearGradient colors={['rgba(7,18,38,0.92)', 'rgba(3,6,13,0.98)']} style={StyleSheet.absoluteFill} />
      <View style={styles.edge} />
      {state.routes.map((r, i) => (
        <TabItem
          key={r.key}
          name={r.name}
          focused={state.index === i}
          onPress={() => {
            if (state.index !== i) haptic.tap();
            navigateToTab(r.key);
          }}
        />
      ))}
    </View>
  );
}

export default function TabsLayout() {
  const { ready, signedIn } = useSession();
  if (ready && !signedIn) return <Redirect href="/login" />;
  return (
    <Tabs tabBar={(p) => <TabBar {...p} />} screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: C.void } }}>
      <Tabs.Screen name="hq" />
      <Tabs.Screen name="map" />
      <Tabs.Screen name="labs" />
      <Tabs.Screen name="profile" />
    </Tabs>
  );
}

const styles = StyleSheet.create({
  bar: { flexDirection: 'row', paddingTop: 8, overflow: 'hidden' },
  edge: { position: 'absolute', top: 0, left: 0, right: 0, height: 1, backgroundColor: C.edge },
  item: { flex: 1, alignItems: 'center', justifyContent: 'center', minHeight: 50, gap: 2 },
  pill: { position: 'absolute', top: 2, width: 56, height: 30, borderRadius: 15, backgroundColor: 'rgba(63,224,255,0.14)' },
  label: { fontSize: 11, fontWeight: '700', letterSpacing: 0.3 },
});
