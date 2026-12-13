import { createContext, useContext, type ReactNode } from 'react';
import { useColorScheme } from 'react-native';
import { useAppStore } from '../../store/appStore';
import { DARK, LIGHT, type Palette } from './tokens';

const ThemeContext = createContext<Palette>(DARK);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const pref = useAppStore((s) => s.settings.theme);
  const system = useColorScheme();
  const palette = pref === 'light' ? LIGHT : pref === 'dark' ? DARK : system === 'light' ? LIGHT : DARK;
  return <ThemeContext.Provider value={palette}>{children}</ThemeContext.Provider>;
}

export function useTheme(): Palette {
  return useContext(ThemeContext);
}
