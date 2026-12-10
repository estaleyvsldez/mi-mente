import { Platform } from 'react-native';
import { Easing } from 'react-native-reanimated';

/** Monospace face: Menlo ships with iOS; other platforms use their system monospace. */
export const MONO = Platform.select({ ios: 'Menlo', default: 'monospace' });

/** Design tokens — see docs/GAME_DESIGN_2.md §1 and §10. */
export const C = {
  void: '#03060D',
  abyss: '#071226',
  deep: '#0B1B36',
  panel: 'rgba(16,36,68,0.55)',
  panelStrong: 'rgba(18,42,82,0.85)',
  edge: 'rgba(80,180,255,0.22)',
  edgeStrong: 'rgba(63,224,255,0.55)',
  electric: '#2F7BFF',
  cyan: '#3FE0FF',
  ice: '#E8F3FF',
  mist: '#8FA6C8',
  dim: '#5A6F92',
  success: '#38E8A0',
  warning: '#FFC45C',
  danger: '#FF5C7A',
  violet: '#A98BFF',
};

export const R = { card: 18, button: 14, chip: 999 };
export const S = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 };

export const T = {
  display: { fontSize: 34, fontWeight: '800' as const, letterSpacing: -0.6, color: C.ice },
  title: { fontSize: 24, fontWeight: '700' as const, letterSpacing: -0.3, color: C.ice },
  heading: { fontSize: 18, fontWeight: '700' as const, color: C.ice },
  body: { fontSize: 16, lineHeight: 23, color: C.ice },
  small: { fontSize: 14, lineHeight: 19, color: C.mist },
  label: { fontSize: 12, fontWeight: '600' as const, color: C.mist },
  mono: { fontFamily: MONO, fontSize: 14, color: C.ice },
};

export const M = {
  fast: 160,
  base: 260,
  slow: 480,
  spring: { damping: 16, stiffness: 180 },
  out: Easing.out(Easing.cubic),
};

export const glow = (color = C.cyan, radius = 16, opacity = 0.45) => ({
  shadowColor: color,
  shadowOpacity: opacity,
  shadowRadius: radius,
  shadowOffset: { width: 0, height: 0 },
});
