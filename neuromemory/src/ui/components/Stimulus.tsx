import { memo } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Svg, { Circle, Polygon, Rect } from 'react-native-svg';
import { getColor } from '../../domain/content/colors';
import { getPictogram, type ShapeKind } from '../../domain/content/pictograms';
import type { Stimulus } from '../../domain/core/types';
import { useTheme } from '../theme/ThemeContext';
import { FONTS, RADIUS } from '../theme/tokens';

export type StimulusSize = 'xl' | 'lg' | 'md' | 'sm';

const BOX: Record<StimulusSize, number> = { xl: 200, lg: 120, md: 64, sm: 40 };

function polygon(points: number, r: number, cx: number, cy: number, rotation = -Math.PI / 2, inner?: number): string {
  const pts: string[] = [];
  const total = inner ? points * 2 : points;
  for (let i = 0; i < total; i++) {
    const rad = inner && i % 2 === 1 ? inner : r;
    const a = rotation + (i * 2 * Math.PI) / total;
    pts.push(`${(cx + rad * Math.cos(a)).toFixed(2)},${(cy + rad * Math.sin(a)).toFixed(2)}`);
  }
  return pts.join(' ');
}

export function ShapeGlyph({ kind, color, size }: { kind: ShapeKind; color: string; size: number }) {
  const c = 50;
  let el;
  switch (kind) {
    case 'circle':
      el = <Circle cx={c} cy={c} r={38} fill={color} />;
      break;
    case 'square':
      el = <Rect x={14} y={14} width={72} height={72} rx={8} fill={color} />;
      break;
    case 'triangle':
      el = <Polygon points={polygon(3, 44, c, 56)} fill={color} />;
      break;
    case 'diamond':
      el = <Polygon points={polygon(4, 42, c, c)} fill={color} />;
      break;
    case 'star':
      el = <Polygon points={polygon(5, 44, c, 53, -Math.PI / 2, 19)} fill={color} />;
      break;
    case 'hexagon':
      el = <Polygon points={polygon(6, 40, c, c, 0)} fill={color} />;
      break;
    case 'cross':
      el = <Polygon points="38,12 62,12 62,38 88,38 88,62 62,62 62,88 38,88 38,62 12,62 12,38 38,38" fill={color} />;
      break;
    case 'ring':
      el = <Circle cx={c} cy={c} r={31} stroke={color} strokeWidth={14} fill="none" />;
      break;
  }
  return (
    <Svg width={size} height={size} viewBox="0 0 100 100">
      {el}
    </Svg>
  );
}

/** Mini cuadrícula 3×3 para representar una posición como opción. */
function CellGlyph({ index, size, side = 3 }: { index: number; size: number; side?: number }) {
  const t = useTheme();
  const cell = size / side;
  return (
    <Svg width={size} height={size}>
      {Array.from({ length: side * side }, (_, i) => (
        <Rect
          key={i}
          x={(i % side) * cell + 2}
          y={Math.floor(i / side) * cell + 2}
          width={cell - 4}
          height={cell - 4}
          rx={3}
          fill={i === index ? t.accent : t.surfaceAlt}
          stroke={t.border}
          strokeWidth={1}
        />
      ))}
    </Svg>
  );
}

/** Descripción textual de un estímulo (accesibilidad y resultados). */
export function describeStimulus(s: Stimulus): string {
  switch (s.kind) {
    case 'number':
      return s.value;
    case 'color':
      return s.name;
    case 'image':
      return getPictogram(s.pictogramId).label;
    case 'word':
      return s.text;
    case 'cell':
      return `Casilla ${s.index + 1}`;
    case 'pair':
      return `${describeStimulus(s.a)} y ${describeStimulus(s.b)}`;
    case 'card':
      return `${describeStimulus(s.item)} sobre ${s.tint.name.toLowerCase()}`;
  }
}

function StimulusViewBase({ stimulus, size = 'lg', framed = false }: { stimulus: Stimulus; size?: StimulusSize; framed?: boolean }) {
  const t = useTheme();
  const box = BOX[size];
  const label = describeStimulus(stimulus);
  let content;
  switch (stimulus.kind) {
    case 'number': {
      const len = stimulus.value.length;
      const base = { xl: 150, lg: 72, md: 34, sm: 20 }[size];
      const fontSize = Math.max(14, Math.round(base / Math.max(1, (len - 1) * 0.42 + 1)));
      content = (
        <Text style={{ fontFamily: FONTS.displayBold, fontSize, color: t.text, letterSpacing: -1, includeFontPadding: false }} maxFontSizeMultiplier={1}>
          {stimulus.value}
        </Text>
      );
      break;
    }
    case 'color':
      content = (
        <View
          style={{
            width: box * 0.82,
            height: box * 0.82,
            borderRadius: RADIUS.lg,
            backgroundColor: stimulus.hex,
            // Los colores casi iguales al fondo (negro en oscuro, blanco en claro) llevan un contorno visible.
            borderWidth: blendsWithBackground(stimulus.hex, t.scheme) ? 1.5 : 1,
            borderColor: blendsWithBackground(stimulus.hex, t.scheme) ? t.textFaint : t.borderStrong,
          }}
        />
      );
      break;
    case 'image': {
      const p = getPictogram(stimulus.pictogramId);
      content = p.shape ? (
        <ShapeGlyph kind={p.shape.kind} color={getColor(p.shape.colorId).hex} size={box * 0.8} />
      ) : (
        <Text style={{ fontSize: box * 0.62, lineHeight: box * 0.78, textAlign: 'center' }} maxFontSizeMultiplier={1}>
          {p.glyph}
        </Text>
      );
      break;
    }
    case 'word': {
      const base = { xl: 44, lg: 30, md: 17, sm: 13 }[size];
      content = (
        <Text
          numberOfLines={2}
          adjustsFontSizeToFit
          style={{ fontFamily: size === 'xl' || size === 'lg' ? FONTS.display : FONTS.bodySemibold, fontSize: base, color: t.text, textAlign: 'center' }}
          maxFontSizeMultiplier={1.2}
        >
          {stimulus.text}
        </Text>
      );
      break;
    }
    case 'cell':
      content = <CellGlyph index={stimulus.index} size={box * 0.8} />;
      break;
    case 'pair':
      return (
        <View accessible accessibilityLabel={label} style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
          <StimulusView stimulus={stimulus.a} size={size} framed />
          <View style={{ width: 18, height: 2, backgroundColor: t.textFaint, borderRadius: 1 }} />
          <StimulusView stimulus={stimulus.b} size={size} framed />
        </View>
      );
    case 'card':
      return (
        <View
          accessible
          accessibilityLabel={label}
          style={{ width: box, height: box, borderRadius: RADIUS.xl, backgroundColor: stimulus.tint.hex, alignItems: 'center', justifyContent: 'center' }}
        >
          <View
            style={{
              width: box * 0.72,
              height: box * 0.72,
              borderRadius: RADIUS.lg,
              backgroundColor: 'rgba(255,255,255,0.88)',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <StimulusView stimulus={stimulus.item} size={size === 'xl' ? 'lg' : size === 'lg' ? 'md' : 'sm'} />
          </View>
        </View>
      );
  }
  return (
    <View
      accessible
      accessibilityLabel={label}
      style={[
        { minWidth: box, minHeight: box, alignItems: 'center', justifyContent: 'center' },
        framed && { borderRadius: RADIUS.lg, backgroundColor: t.surface, borderWidth: StyleSheet.hairlineWidth, borderColor: t.border, padding: 4 },
      ]}
    >
      {content}
    </View>
  );
}

export const StimulusView = memo(StimulusViewBase);

/** Luminancia relativa (sRGB) de un color #rrggbb. */
function luminance(hex: string): number {
  const n = parseInt(hex.slice(1, 7), 16);
  const ch = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
}

function blendsWithBackground(hex: string, scheme: 'light' | 'dark'): boolean {
  const l = luminance(hex);
  return scheme === 'dark' ? l < 0.03 : l > 0.8;
}
