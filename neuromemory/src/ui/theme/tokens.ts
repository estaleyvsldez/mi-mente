import type { CategoryId } from '../../domain/core/types';

/**
 * Identidad visual de NeuroMemory.
 * - Oscuro "Tinta": fondo casi negro azulado, texto blanco cálido.
 * - Claro "Papel": fondo marfil, texto tinta.
 * - Acento "Ámbar sináptico" (señal, acción principal) y "Ion" (cian, información).
 * - Display: Space Grotesk (números y títulos). Texto: Inter.
 */
export interface Palette {
  scheme: 'light' | 'dark';
  bg: string;
  surface: string;
  surfaceAlt: string;
  surfaceRaised: string;
  border: string;
  borderStrong: string;
  text: string;
  textMuted: string;
  textFaint: string;
  accent: string;
  accentText: string;
  accentSoft: string;
  ion: string;
  ionSoft: string;
  success: string;
  successSoft: string;
  danger: string;
  dangerSoft: string;
  warning: string;
  warningSoft: string;
  gridLine: string;
  stimulusBg: string;
  categories: Record<CategoryId, string>;
}

// Paleta categórica validada (8 tonos, orden fijo) con su escalón para cada modo.
const CATEGORY_LIGHT: Record<CategoryId, string> = {
  numbers: '#257de0',
  colors: '#f47230',
  images: '#00b894',
  words: '#f2a600',
  texts: '#ee7fac',
  animalsObjects: '#008a17',
  spatial: '#6a4ce2',
  mixed: '#ec4647',
};
const CATEGORY_DARK: Record<CategoryId, string> = {
  numbers: '#338ced',
  colors: '#e76624',
  images: '#00a888',
  words: '#d28e05',
  texts: '#e24d8b',
  animalsObjects: '#0aac23',
  spatial: '#9887ef',
  mixed: '#eb6263',
};

export const DARK: Palette = {
  scheme: 'dark',
  bg: '#0B0D12',
  surface: '#14171F',
  surfaceAlt: '#1B1F2A',
  surfaceRaised: '#222736',
  border: '#252A38',
  borderStrong: '#363C4E',
  text: '#F3F1EC',
  textMuted: '#A3A8B8',
  textFaint: '#6C7286',
  accent: '#FFB547',
  accentText: '#1A1204',
  accentSoft: 'rgba(255,181,71,0.14)',
  ion: '#5ED3C9',
  ionSoft: 'rgba(94,211,201,0.14)',
  success: '#4CD38A',
  successSoft: 'rgba(76,211,138,0.15)',
  danger: '#FF6B6B',
  dangerSoft: 'rgba(255,107,107,0.15)',
  warning: '#F5A524',
  warningSoft: 'rgba(245,165,36,0.15)',
  gridLine: '#20242F',
  stimulusBg: '#10131A',
  categories: CATEGORY_DARK,
};

export const LIGHT: Palette = {
  scheme: 'light',
  bg: '#F5F2EB',
  surface: '#FFFFFF',
  surfaceAlt: '#EEE9DF',
  surfaceRaised: '#FFFFFF',
  border: '#E2DCCF',
  borderStrong: '#CFC7B6',
  text: '#15171C',
  textMuted: '#5F6470',
  textFaint: '#8C909B',
  accent: '#B86E00',
  accentText: '#FFFFFF',
  accentSoft: 'rgba(184,110,0,0.10)',
  ion: '#0E7C74',
  ionSoft: 'rgba(14,124,116,0.10)',
  success: '#1D8A50',
  successSoft: 'rgba(29,138,80,0.10)',
  danger: '#C93A36',
  dangerSoft: 'rgba(201,58,54,0.10)',
  warning: '#A86400',
  warningSoft: 'rgba(168,100,0,0.10)',
  gridLine: '#ECE6DA',
  stimulusBg: '#FBFAF6',
  categories: CATEGORY_LIGHT,
};

export const FONTS = {
  display: 'SpaceGrotesk_600SemiBold',
  displayMedium: 'SpaceGrotesk_500Medium',
  displayBold: 'SpaceGrotesk_700Bold',
  body: 'Inter_400Regular',
  bodyMedium: 'Inter_500Medium',
  bodySemibold: 'Inter_600SemiBold',
} as const;

export const SPACE = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, xxxl: 48 } as const;
export const RADIUS = { sm: 8, md: 12, lg: 18, xl: 24, pill: 999 } as const;

export const TYPE = {
  hero: { fontFamily: FONTS.displayBold, fontSize: 40, lineHeight: 44, letterSpacing: -1 },
  title: { fontFamily: FONTS.display, fontSize: 28, lineHeight: 34, letterSpacing: -0.6 },
  heading: { fontFamily: FONTS.display, fontSize: 20, lineHeight: 26, letterSpacing: -0.3 },
  subheading: { fontFamily: FONTS.bodySemibold, fontSize: 16, lineHeight: 22 },
  body: { fontFamily: FONTS.body, fontSize: 15, lineHeight: 22 },
  bodyStrong: { fontFamily: FONTS.bodySemibold, fontSize: 15, lineHeight: 22 },
  small: { fontFamily: FONTS.body, fontSize: 13, lineHeight: 18 },
  caption: { fontFamily: FONTS.bodyMedium, fontSize: 11, lineHeight: 14, letterSpacing: 0.8, textTransform: 'uppercase' as const },
  metric: { fontFamily: FONTS.displayBold, fontSize: 26, lineHeight: 30, letterSpacing: -0.5 },
} as const;
