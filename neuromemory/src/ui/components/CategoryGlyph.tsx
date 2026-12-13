import Svg, { Circle, Path, Rect } from 'react-native-svg';
import type { CategoryId } from '../../domain/core/types';
import { useTheme } from '../theme/ThemeContext';

/** Glifo geométrico propio de cada categoría (32×32). */
export function CategoryGlyph({ category, size = 28, color }: { category: CategoryId; size?: number; color?: string }) {
  const t = useTheme();
  const c = color ?? t.categories[category];
  const s = { stroke: c, strokeWidth: 2.2, fill: 'none', strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  let body;
  switch (category) {
    case 'numbers':
      body = (
        <>
          <Path d="M7 10l3-2v16" {...s} />
          <Path d="M15 11a3 3 0 1 1 5.2 2L15 24h6" {...s} />
          <Path d="M24 8h4l-3 6a3.5 3.5 0 1 1-2.6 6" {...s} />
        </>
      );
      break;
    case 'colors':
      body = (
        <>
          <Circle cx={12} cy={13} r={6} fill={c} fillOpacity={0.35} stroke={c} strokeWidth={2} />
          <Circle cx={20} cy={13} r={6} fill={c} fillOpacity={0.6} stroke={c} strokeWidth={2} />
          <Circle cx={16} cy={20} r={6} fill={c} fillOpacity={0.9} stroke={c} strokeWidth={2} />
        </>
      );
      break;
    case 'images':
      body = (
        <>
          <Rect x={5} y={7} width={22} height={18} rx={3} {...s} />
          <Path d="M5 21l6-6 5 5 3-3 8 8" {...s} />
          <Circle cx={21} cy={12} r={2} fill={c} />
        </>
      );
      break;
    case 'words':
      body = (
        <>
          <Path d="M5 23l5-14 5 14" {...s} />
          <Path d="M7 18h6" {...s} />
          <Circle cx={22} cy={19.5} r={3.8} {...s} />
          <Path d="M25.8 15.5v8" {...s} />
        </>
      );
      break;
    case 'texts':
      body = (
        <>
          <Path d="M6 9h20" {...s} />
          <Path d="M6 14h20" {...s} />
          <Path d="M6 19h20" {...s} />
          <Path d="M6 24h12" {...s} />
        </>
      );
      break;
    case 'animalsObjects':
      body = (
        <>
          <Circle cx={10} cy={11} r={2.6} fill={c} />
          <Circle cx={16} cy={8.5} r={2.6} fill={c} />
          <Circle cx={22} cy={11} r={2.6} fill={c} />
          <Path d="M10 22c0-4 2.7-7 6-7s6 3 6 7c0 2-1.6 3-3 3-1.3 0-1.9-.8-3-.8s-1.7.8-3 .8c-1.4 0-3-1-3-3z" fill={c} fillOpacity={0.85} />
        </>
      );
      break;
    case 'spatial':
      body = (
        <>
          {[0, 1, 2].flatMap((r) =>
            [0, 1, 2].map((col) => {
              const on = (r === 0 && col === 0) || (r === 1 && col === 1) || (r === 2 && col === 1);
              return (
                <Rect key={`${r}${col}`} x={5 + col * 8} y={5 + r * 8} width={6} height={6} rx={1.6} fill={on ? c : 'none'} stroke={c} strokeWidth={1.6} />
              );
            }),
          )}
        </>
      );
      break;
    case 'mixed':
      body = (
        <>
          <Rect x={5} y={5} width={9} height={9} rx={2} fill={c} />
          <Circle cx={22.5} cy={9.5} r={4.5} {...s} />
          <Path d="M5 26l4.5-8 4.5 8z" {...s} />
          <Path d="M19 19h7M19 23h5" {...s} />
        </>
      );
      break;
  }
  return (
    <Svg width={size} height={size} viewBox="0 0 32 32" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      {body}
    </Svg>
  );
}
