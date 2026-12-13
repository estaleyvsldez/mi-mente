import Svg, { Circle, Path, Rect } from 'react-native-svg';
import { useTheme } from '../theme/ThemeContext';

/** Conjunto de iconos propio (trazo de 1,8 px sobre rejilla de 24). */
export type IconName =
  | 'home'
  | 'train'
  | 'stats'
  | 'history'
  | 'profile'
  | 'back'
  | 'close'
  | 'check'
  | 'cross'
  | 'play'
  | 'settings'
  | 'flame'
  | 'trophy'
  | 'target'
  | 'clock'
  | 'bolt'
  | 'chevron'
  | 'plus'
  | 'minus'
  | 'trash'
  | 'list'
  | 'refresh'
  | 'eye'
  | 'undo'
  | 'save'
  | 'calendar'
  | 'layers'
  | 'info'
  | 'download'
  | 'lock';

const PATHS: Record<IconName, string[]> = {
  home: ['M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-4.5v-6h-5v6H5a1 1 0 0 1-1-1z'],
  train: ['M12 3a6 6 0 0 0-3.5 10.9V17h7v-3.1A6 6 0 0 0 12 3z', 'M9.5 20.5h5', 'M12 7v3.5', 'M10.5 9h3'],
  stats: ['M4 20h16', 'M7 16v-5', 'M12 16V6', 'M17 16v-8'],
  history: ['M3.5 12a8.5 8.5 0 1 0 2.6-6.1', 'M3.5 4v4h4', 'M12 8v4.5l3 2'],
  profile: ['M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', 'M4.5 20.5c1.2-3.6 4-5.5 7.5-5.5s6.3 1.9 7.5 5.5'],
  back: ['M15 5l-7 7 7 7'],
  close: ['M6 6l12 12', 'M18 6 6 18'],
  check: ['M5 12.5l4.5 4.5L19 7.5'],
  cross: ['M7 7l10 10', 'M17 7 7 17'],
  play: ['M8 5.5v13l10.5-6.5z'],
  settings: [
    'M12 15.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4z',
    'M19.4 13.5a7.6 7.6 0 0 0 0-3l2-1.5-2-3.4-2.3 1a7.5 7.5 0 0 0-2.6-1.5L14 2.6h-4l-.4 2.5A7.5 7.5 0 0 0 7 6.6l-2.3-1-2 3.4 2 1.5a7.6 7.6 0 0 0 0 3l-2 1.5 2 3.4 2.3-1a7.5 7.5 0 0 0 2.6 1.5l.4 2.5h4l.4-2.5a7.5 7.5 0 0 0 2.6-1.5l2.3 1 2-3.4z',
  ],
  flame: ['M12 21c3.9 0 6.5-2.6 6.5-6.3 0-4.2-3.4-6.2-4.6-10.2-2.4 1.6-3.4 3.9-3.4 6-1-.6-1.7-1.7-1.9-3-1.9 1.8-3.1 4.3-3.1 7.2C5.5 18.4 8.1 21 12 21z'],
  trophy: ['M7.5 4h9v5a4.5 4.5 0 0 1-9 0z', 'M7.5 6H4.5a3 3 0 0 0 3 4', 'M16.5 6h3a3 3 0 0 1-3 4', 'M12 13.5V17', 'M8.5 20.5h7', 'M9.5 17h5v3.5h-5z'],
  target: ['M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17z', 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', 'M12 12h.01'],
  clock: ['M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17z', 'M12 7.5V12l3 2'],
  bolt: ['M13.5 3 5.5 13.5h6l-1 7.5 8-10.5h-6z'],
  chevron: ['M9 5.5 15.5 12 9 18.5'],
  plus: ['M12 5v14', 'M5 12h14'],
  minus: ['M5 12h14'],
  trash: ['M4.5 6.5h15', 'M9.5 6.5V4.5h5v2', 'M6.5 6.5l1 13.5h9l1-13.5', 'M10.3 10.5v6', 'M13.7 10.5v6'],
  list: ['M9 6.5h11', 'M9 12h11', 'M9 17.5h11', 'M4.5 6.5h.01', 'M4.5 12h.01', 'M4.5 17.5h.01'],
  refresh: ['M19.5 12a7.5 7.5 0 1 1-2.2-5.3', 'M19.5 4.5v4h-4'],
  eye: ['M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z', 'M12 14.8a2.8 2.8 0 1 0 0-5.6 2.8 2.8 0 0 0 0 5.6z'],
  undo: ['M9 7.5 4.5 12 9 16.5', 'M4.5 12h10a5 5 0 0 1 0 10h-2'],
  save: ['M5 4h11l3 3v13H5z', 'M8 4v5h7V4', 'M8 20v-6h8v6'],
  calendar: ['M4.5 6.5h15v14h-15z', 'M4.5 10.5h15', 'M8.5 3.5v5', 'M15.5 3.5v5'],
  layers: ['M12 4 3.5 8.5 12 13l8.5-4.5z', 'M3.5 12.5 12 17l8.5-4.5', 'M3.5 16.5 12 21l8.5-4.5'],
  info: ['M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17z', 'M12 11v5.5', 'M12 7.5h.01'],
  download: ['M12 4v11', 'M7.5 10.5 12 15l4.5-4.5', 'M5 19.5h14'],
  lock: ['M6.5 10.5h11v10h-11z', 'M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5'],
};

export function Icon({ name, size = 22, color, strokeWidth = 1.8 }: { name: IconName; size?: number; color?: string; strokeWidth?: number }) {
  const t = useTheme();
  const c = color ?? t.text;
  const filled = name === 'play';
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      {PATHS[name].map((d, i) => (
        <Path key={i} d={d} stroke={c} strokeWidth={strokeWidth} fill={filled ? c : 'none'} strokeLinecap="round" strokeLinejoin="round" />
      ))}
    </Svg>
  );
}

/** Logotipo: nodos sinápticos que trazan una «N» dentro de una órbita. */
export function Logo({ size = 40, color, accent }: { size?: number; color?: string; accent?: string }) {
  const t = useTheme();
  const c = color ?? t.text;
  const a = accent ?? t.accent;
  return (
    <Svg width={size} height={size} viewBox="0 0 48 48" accessibilityLabel="NeuroMemory">
      <Circle cx={24} cy={24} r={21} stroke={c} strokeOpacity={0.18} strokeWidth={2} fill="none" />
      <Path d="M14 33V15l20 18V15" stroke={c} strokeWidth={3} fill="none" strokeLinecap="round" strokeLinejoin="round" />
      <Circle cx={14} cy={15} r={4} fill={a} />
      <Circle cx={34} cy={33} r={4} fill={a} />
      <Circle cx={14} cy={33} r={2.6} fill={c} />
      <Circle cx={34} cy={15} r={2.6} fill={c} />
      <Rect x={22.5} y={22.5} width={3} height={3} rx={1.5} fill={a} />
    </Svg>
  );
}
