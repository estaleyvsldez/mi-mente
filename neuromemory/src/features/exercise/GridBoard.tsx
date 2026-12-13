import { memo } from 'react';
import { Pressable, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import type { Stimulus } from '../../domain/core/types';
import { describeStimulus, StimulusView } from '../../ui/components/Stimulus';
import { useTheme } from '../../ui/theme/ThemeContext';
import { FONTS, RADIUS } from '../../ui/theme/tokens';

export type CellState = 'idle' | 'highlight' | 'selected' | 'correct' | 'wrong' | 'missed';

export interface BoardCell {
  stimulus?: Stimulus;
  state?: CellState;
  /** Número de orden (recuerdo ordenado). */
  badge?: string;
}

interface Props {
  rows: number;
  cols: number;
  cells: Record<number, BoardCell>;
  onPressCell?: (index: number) => void;
  /** Ancho máximo del tablero (por defecto, ancho de pantalla menos márgenes). */
  maxWidth?: number;
  compact?: boolean;
}

function GridBoardBase({ rows, cols, cells, onPressCell, maxWidth, compact }: Props) {
  const t = useTheme();
  const { width } = useWindowDimensions();
  const boardWidth = Math.min(maxWidth ?? width - 32, compact ? 200 : 420);
  const gap = compact ? 4 : cols > 5 ? 6 : 8;
  const cellSize = Math.floor((boardWidth - gap * (cols - 1)) / cols);
  const colorFor = (state: CellState | undefined) => {
    switch (state) {
      case 'highlight':
        return { bg: t.accent, border: t.accent };
      case 'selected':
        return { bg: t.ionSoft, border: t.ion };
      case 'correct':
        return { bg: t.successSoft, border: t.success };
      case 'wrong':
        return { bg: t.dangerSoft, border: t.danger };
      case 'missed':
        return { bg: 'transparent', border: t.warning };
      default:
        return { bg: t.surfaceAlt, border: t.border };
    }
  };
  return (
    <View style={{ width: cellSize * cols + gap * (cols - 1), alignSelf: 'center', gap }} accessibilityRole={onPressCell ? undefined : 'image'}>
      {Array.from({ length: rows }, (_, r) => (
        <View key={r} style={{ flexDirection: 'row', gap }}>
          {Array.from({ length: cols }, (_, c) => {
            const index = r * cols + c;
            const cell = cells[index] ?? {};
            const { bg, border } = colorFor(cell.state);
            const stimulusSize = cellSize >= 80 ? 'md' : 'sm';
            const label = `Fila ${r + 1}, columna ${c + 1}${cell.stimulus ? `: ${describeStimulus(cell.stimulus)}` : ''}${cell.state && cell.state !== 'idle' ? ` (${cellStateLabel(cell.state)})` : ''}`;
            const inner = (
              <>
                {cell.stimulus ? (
                  cell.stimulus.kind === 'color' ? (
                    <View style={{ position: 'absolute', top: 3, left: 3, right: 3, bottom: 3, borderRadius: RADIUS.sm, backgroundColor: cell.stimulus.hex }} />
                  ) : (
                    <View style={{ transform: [{ scale: Math.min(1, cellSize / (stimulusSize === 'md' ? 70 : 44)) }] }}>
                      <StimulusView stimulus={cell.stimulus} size={stimulusSize} />
                    </View>
                  )
                ) : null}
                {cell.badge ? (
                  <View style={[styles.badge, { backgroundColor: t.text }]}>
                    <Text style={{ color: t.bg, fontFamily: FONTS.displayBold, fontSize: 12 }}>{cell.badge}</Text>
                  </View>
                ) : null}
              </>
            );
            const style = [
              styles.cell,
              { width: cellSize, height: cellSize, backgroundColor: bg, borderColor: border, borderWidth: cell.state === 'missed' ? 2 : 1 },
            ];
            return onPressCell ? (
              <Pressable
                key={c}
                accessibilityRole="button"
                accessibilityLabel={label}
                onPress={() => onPressCell(index)}
                style={({ pressed }) => [style, pressed && { opacity: 0.75 }]}
              >
                {inner}
              </Pressable>
            ) : (
              <View key={c} style={style} accessible accessibilityLabel={label}>
                {inner}
              </View>
            );
          })}
        </View>
      ))}
    </View>
  );
}

export function cellStateLabel(s: CellState): string {
  return { idle: '', highlight: 'iluminada', selected: 'seleccionada', correct: 'correcta', wrong: 'incorrecta', missed: 'olvidada' }[s];
}

export const GridBoard = memo(GridBoardBase);

const styles = StyleSheet.create({
  cell: { borderRadius: RADIUS.sm + 2, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  badge: {
    position: 'absolute',
    top: 3,
    right: 3,
    minWidth: 18,
    height: 18,
    borderRadius: 9,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
  },
});
