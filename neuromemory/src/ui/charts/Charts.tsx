import { useState } from 'react';
import { Pressable, StyleSheet, View, type LayoutChangeEvent } from 'react-native';
import Svg, { Circle, Line, Path, Rect, Text as SvgText } from 'react-native-svg';
import { useTheme } from '../theme/ThemeContext';
import { FONTS, RADIUS, SPACE } from '../theme/tokens';
import { Row, T } from '../components/primitives';

/**
 * Gráficas propias en SVG. Una sola serie por gráfica (sin leyenda): trazo de 2 px,
 * marcadores de 8 px, rejilla discreta, valores al tocar y vista de tabla accesible.
 */
export interface Point {
  label: string;
  /** null = sin datos en ese periodo (hueco en la línea). */
  value: number | null;
  detail?: string;
}

interface ChartProps {
  data: Point[];
  height?: number;
  /** Máximo del eje Y (por defecto, el máximo de los datos). */
  max?: number;
  format: (v: number) => string;
  color?: string;
  title: string;
}

const PAD = { top: 16, right: 12, bottom: 26, left: 40 };

function niceMax(v: number): number {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  const n = v / p;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p;
}

function useWidth() {
  const [width, setWidth] = useState(0);
  return { width, onLayout: (e: LayoutChangeEvent) => setWidth(e.nativeEvent.layout.width) };
}

function Tooltip({ point, format }: { point: Point; format: (v: number) => string }) {
  const t = useTheme();
  return (
    <View style={[styles.tooltip, { backgroundColor: t.surfaceRaised, borderColor: t.borderStrong }]} accessibilityLiveRegion="polite">
      <T variant="small" tone="muted">
        {point.label}
      </T>
      <T variant="bodyStrong">{point.value === null ? 'Sin datos' : format(point.value)}</T>
      {point.detail ? (
        <T variant="small" tone="muted">
          {point.detail}
        </T>
      ) : null}
    </View>
  );
}

function TableView({ data, format }: { data: Point[]; format: (v: number) => string }) {
  const t = useTheme();
  return (
    <View style={{ marginTop: SPACE.sm }}>
      {data.map((p, i) => (
        <Row key={i} style={{ justifyContent: 'space-between', paddingVertical: 6, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: t.border }}>
          <T variant="small" tone="muted">
            {p.label}
          </T>
          <T variant="small">
            {p.value === null ? '—' : format(p.value)}
            {p.detail ? ` · ${p.detail}` : ''}
          </T>
        </Row>
      ))}
    </View>
  );
}

function ChartFrame({
  title,
  children,
  data,
  format,
  selected,
}: {
  title: string;
  children: React.ReactNode;
  data: Point[];
  format: (v: number) => string;
  selected: number | null;
}) {
  const [table, setTable] = useState(false);
  return (
    <View>
      <Row style={{ justifyContent: 'space-between', marginBottom: SPACE.sm }}>
        <T variant="subheading">{title}</T>
        <Pressable accessibilityRole="button" accessibilityLabel={table ? 'Ver gráfica' : 'Ver como tabla'} onPress={() => setTable(!table)} hitSlop={8}>
          <T variant="small" tone="accent">
            {table ? 'Gráfica' : 'Tabla'}
          </T>
        </Pressable>
      </Row>
      {table ? (
        <TableView data={data} format={format} />
      ) : (
        <>
          {children}
          <View style={{ minHeight: 58, marginTop: SPACE.sm }}>
            {selected !== null && data[selected] ? (
              <Tooltip point={data[selected]} format={format} />
            ) : (
              <T variant="small" tone="faint">
                Toca la gráfica para ver cada valor.
              </T>
            )}
          </View>
        </>
      )}
    </View>
  );
}

export function LineChart({ data, height = 170, max, format, color, title }: ChartProps) {
  const t = useTheme();
  const { width, onLayout } = useWidth();
  const [selected, setSelected] = useState<number | null>(null);
  const values = data.map((d) => d.value).filter((v): v is number => v !== null);
  const yMax = max ?? niceMax(Math.max(1, ...values));
  const innerW = Math.max(1, width - PAD.left - PAD.right);
  const innerH = height - PAD.top - PAD.bottom;
  const x = (i: number) => PAD.left + (data.length <= 1 ? innerW / 2 : (i * innerW) / (data.length - 1));
  const y = (v: number) => PAD.top + innerH - (v / yMax) * innerH;
  const stroke = color ?? t.accent;

  // Segmentos continuos (los huecos sin datos no se unen).
  let d = '';
  let pen = false;
  data.forEach((p, i) => {
    if (p.value === null) {
      pen = false;
      return;
    }
    d += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.value).toFixed(1)} `;
    pen = true;
  });
  const ticks = [0, 0.5, 1].map((f) => f * yMax);
  const labelEvery = Math.ceil(data.length / 6);

  return (
    <ChartFrame title={title} data={data} format={format} selected={selected}>
      <View onLayout={onLayout} style={{ height }} accessibilityLabel={`${title}. Usa la vista de tabla para leer los valores.`}>
        {width > 0 ? (
          <Svg width={width} height={height}>
            {ticks.map((v) => (
              <Line key={v} x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} stroke={t.gridLine} strokeWidth={1} />
            ))}
            {ticks.map((v) => (
              <SvgText key={`l${v}`} x={PAD.left - 8} y={y(v) + 4} fontSize={10} fill={t.textFaint} textAnchor="end" fontFamily={FONTS.body}>
                {format(v)}
              </SvgText>
            ))}
            {data.map((p, i) =>
              (data.length - 1 - i) % labelEvery === 0 ? (
                <SvgText key={`x${i}`} x={x(i)} y={height - 8} fontSize={10} fill={t.textFaint} textAnchor="middle" fontFamily={FONTS.body}>
                  {p.label}
                </SvgText>
              ) : null,
            )}
            {selected !== null ? <Line x1={x(selected)} x2={x(selected)} y1={PAD.top} y2={PAD.top + innerH} stroke={t.borderStrong} strokeWidth={1} /> : null}
            <Path d={d} stroke={stroke} strokeWidth={2} fill="none" strokeLinejoin="round" strokeLinecap="round" />
            {data.map((p, i) =>
              p.value !== null ? (
                <Circle key={`c${i}`} cx={x(i)} cy={y(p.value)} r={selected === i ? 5.5 : 4} fill={stroke} stroke={t.surface} strokeWidth={2} />
              ) : null,
            )}
            {/* Zonas táctiles más anchas que los marcadores */}
            {data.map((_, i) => (
              <Rect
                key={`h${i}`}
                x={x(i) - innerW / Math.max(1, data.length - 1) / 2}
                y={0}
                width={Math.max(24, innerW / Math.max(1, data.length - 1))}
                height={height}
                fill="transparent"
                onPress={() => setSelected(selected === i ? null : i)}
              />
            ))}
          </Svg>
        ) : null}
      </View>
    </ChartFrame>
  );
}

export function BarChart({ data, height = 170, max, format, color, title }: ChartProps) {
  const t = useTheme();
  const { width, onLayout } = useWidth();
  const [selected, setSelected] = useState<number | null>(null);
  const values = data.map((d) => d.value ?? 0);
  const yMax = max ?? niceMax(Math.max(1, ...values));
  const innerW = Math.max(1, width - PAD.left - PAD.right);
  const innerH = height - PAD.top - PAD.bottom;
  const slot = innerW / Math.max(1, data.length);
  const barW = Math.min(28, slot - 2); // ≥2 px de separación entre barras
  const y = (v: number) => PAD.top + innerH - (v / yMax) * innerH;
  const fill = color ?? t.accent;
  const ticks = [0, 0.5, 1].map((f) => f * yMax);
  const labelEvery = Math.ceil(data.length / 7);
  const r = Math.min(4, barW / 2);
  return (
    <ChartFrame title={title} data={data} format={format} selected={selected}>
      <View onLayout={onLayout} style={{ height }} accessibilityLabel={`${title}. Usa la vista de tabla para leer los valores.`}>
        {width > 0 ? (
          <Svg width={width} height={height}>
            {ticks.map((v) => (
              <Line key={v} x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} stroke={t.gridLine} strokeWidth={1} />
            ))}
            {ticks.map((v) => (
              <SvgText key={`l${v}`} x={PAD.left - 8} y={y(v) + 4} fontSize={10} fill={t.textFaint} textAnchor="end" fontFamily={FONTS.body}>
                {format(v)}
              </SvgText>
            ))}
            {data.map((p, i) => {
              const v = p.value ?? 0;
              const cx = PAD.left + slot * i + slot / 2;
              const top = y(v);
              const h = PAD.top + innerH - top;
              // Extremo superior redondeado, anclado a la línea base.
              const path =
                h <= 0
                  ? ''
                  : `M${cx - barW / 2},${PAD.top + innerH} V${top + Math.min(r, h)} Q${cx - barW / 2},${top} ${cx - barW / 2 + r},${top} H${cx + barW / 2 - r} Q${cx + barW / 2},${top} ${cx + barW / 2},${top + Math.min(r, h)} V${PAD.top + innerH} Z`;
              return <Path key={i} d={path} fill={fill} opacity={selected === null || selected === i ? 1 : 0.45} />;
            })}
            {data.map((p, i) =>
              (data.length - 1 - i) % labelEvery === 0 ? (
                <SvgText
                  key={`x${i}`}
                  x={PAD.left + slot * i + slot / 2}
                  y={height - 8}
                  fontSize={10}
                  fill={t.textFaint}
                  textAnchor="middle"
                  fontFamily={FONTS.body}
                >
                  {p.label}
                </SvgText>
              ) : null,
            )}
            {data.map((_, i) => (
              <Rect
                key={`h${i}`}
                x={PAD.left + slot * i}
                y={0}
                width={slot}
                height={height}
                fill="transparent"
                onPress={() => setSelected(selected === i ? null : i)}
              />
            ))}
          </Svg>
        ) : null}
      </View>
    </ChartFrame>
  );
}

/** Barras horizontales etiquetadas (una fila por categoría; el nombre siempre visible). */
export function LabeledBars({
  rows,
  format,
  max = 1,
}: {
  rows: Array<{ label: string; value: number | null; color: string; detail?: string }>;
  format: (v: number) => string;
  max?: number;
}) {
  const t = useTheme();
  return (
    <View style={{ gap: SPACE.md }}>
      {rows.map((r) => (
        <View key={r.label} accessible accessibilityLabel={`${r.label}: ${r.value === null ? 'sin datos' : format(r.value)}${r.detail ? `, ${r.detail}` : ''}`}>
          <Row style={{ justifyContent: 'space-between', marginBottom: 4 }}>
            <Row gap={8}>
              <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: r.color }} />
              <T variant="small">{r.label}</T>
            </Row>
            <T variant="small" tone={r.value === null ? 'faint' : 'default'} style={{ fontFamily: FONTS.bodySemibold }}>
              {r.value === null ? 'Sin datos' : format(r.value)}
              {r.detail ? <T variant="small" tone="muted">{`  ${r.detail}`}</T> : null}
            </T>
          </Row>
          <View style={{ height: 8, borderRadius: 4, backgroundColor: t.surfaceAlt, overflow: 'hidden' }}>
            <View style={{ height: 8, borderRadius: 4, width: `${Math.max(0, Math.min(1, (r.value ?? 0) / max)) * 100}%`, backgroundColor: r.color }} />
          </View>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  tooltip: { borderWidth: StyleSheet.hairlineWidth, borderRadius: RADIUS.md, paddingHorizontal: SPACE.md, paddingVertical: SPACE.sm, alignSelf: 'flex-start' },
});
