import Svg, { Circle, Ellipse, Path, Rect } from 'react-native-svg';

export type IconName = 'hq' | 'map' | 'lab' | 'profile' | 'lock' | 'play' | 'bolt' | 'trophy' | 'clock' | 'coin' | 'check' | 'close' | 'hint' | 'mission' | 'lesson' | 'exam';

/** Line icons drawn in SVG (no icon font dependency). */
export function Icon({ name, size = 22, color = '#E8F3FF', stroke = 1.8 }: { name: IconName; size?: number; color?: string; stroke?: number }) {
  const p = { stroke: color, strokeWidth: stroke, fill: 'none', strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      {name === 'hq' && (
        <>
          <Path d="M4 11 L12 4 L20 11 V20 H4 Z" {...p} />
          <Rect x={9.5} y={13} width={5} height={7} {...p} />
        </>
      )}
      {name === 'map' && <Path d="M3 6 L9 4 L15 6 L21 4 V18 L15 20 L9 18 L3 20 Z M9 4 V18 M15 6 V20" {...p} />}
      {name === 'lab' && (
        <>
          <Ellipse cx={12} cy={6} rx={7} ry={2.6} {...p} />
          <Path d="M5 6 V18 C5 19.5 8 20.6 12 20.6 C16 20.6 19 19.5 19 18 V6 M5 12 C5 13.5 8 14.6 12 14.6 C16 14.6 19 13.5 19 12" {...p} />
        </>
      )}
      {name === 'profile' && (
        <>
          <Circle cx={12} cy={8} r={3.6} {...p} />
          <Path d="M5 20 C5.5 15.8 8.5 13.8 12 13.8 C15.5 13.8 18.5 15.8 19 20" {...p} />
        </>
      )}
      {name === 'lock' && (
        <>
          <Rect x={5} y={10.5} width={14} height={10} rx={2.2} {...p} />
          <Path d="M8 10.5 V8 A4 4 0 0 1 16 8 V10.5" {...p} />
        </>
      )}
      {name === 'play' && <Path d="M8 5 L19 12 L8 19 Z" {...p} fill={color} />}
      {name === 'bolt' && <Path d="M13 2 L4 14 H11 L10 22 L20 9 H13 Z" {...p} />}
      {name === 'trophy' && <Path d="M7 4 H17 V9 A5 5 0 0 1 7 9 Z M7 6 H4 A3 3 0 0 0 7 11 M17 6 H20 A3 3 0 0 1 17 11 M12 14 V18 M8 20 H16" {...p} />}
      {name === 'clock' && (
        <>
          <Circle cx={12} cy={12} r={8.5} {...p} />
          <Path d="M12 7.5 V12 L15 14" {...p} />
        </>
      )}
      {name === 'coin' && (
        <>
          <Circle cx={12} cy={12} r={8.5} {...p} />
          <Path d="M14.5 9 C13.8 8.2 12.9 8 12 8 C10.3 8 9.5 9 9.5 10 C9.5 12.6 14.5 11.4 14.5 14 C14.5 15 13.6 16 12 16 C11 16 10 15.7 9.4 15 M12 6.5 V8 M12 16 V17.5" {...p} />
        </>
      )}
      {name === 'check' && <Path d="M5 12.5 L10 17.5 L19 7" {...p} />}
      {name === 'close' && <Path d="M6 6 L18 18 M18 6 L6 18" {...p} />}
      {name === 'hint' && <Path d="M9 18 H15 M10 21 H14 M12 3 A6 6 0 0 0 8 13.5 C8.8 14.3 9 15 9 16 H15 C15 15 15.2 14.3 16 13.5 A6 6 0 0 0 12 3 Z" {...p} />}
      {name === 'mission' && <Path d="M4 21 V4 M4 4 H17 L14.5 8 L17 12 H4" {...p} />}
      {name === 'lesson' && <Path d="M3 7 L12 3 L21 7 L12 11 Z M7 9 V15 C7 16.5 9.5 18 12 18 C14.5 18 17 16.5 17 15 V9" {...p} />}
      {name === 'exam' && <Path d="M7 3 H17 V21 H7 Z M10 8 H14 M10 12 H14 M10 16 H12" {...p} />}
    </Svg>
  );
}
