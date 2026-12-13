import { ScrollView, Text, View, useWindowDimensions } from 'react-native';
import type { Display } from '../../domain/core/types';
import { StimulusView, type StimulusSize } from '../../ui/components/Stimulus';
import { T } from '../../ui/components/primitives';
import { useTheme } from '../../ui/theme/ThemeContext';
import { FONTS, RADIUS, SPACE } from '../../ui/theme/tokens';
import { GridBoard, type BoardCell } from './GridBoard';

/** Representa un paso de la presentación. */
export function DisplayView({ display }: { display: Display }) {
  const t = useTheme();
  const { width } = useWindowDimensions();
  switch (display.type) {
    case 'single':
      return <StimulusView stimulus={display.stimulus} size="xl" />;
    case 'row': {
      const n = display.stimuli.length;
      const allWords = display.stimuli.every((s) => s.kind === 'word');
      if (allWords && n > 2) {
        return (
          <View style={{ gap: SPACE.sm, alignItems: 'center' }}>
            {display.stimuli.map((s, i) => (
              <Text key={i} style={{ fontFamily: FONTS.display, fontSize: n > 10 ? 20 : 26, color: t.text }}>
                {s.kind === 'word' ? s.text : ''}
              </Text>
            ))}
          </View>
        );
      }
      const size: StimulusSize = n <= 2 ? 'lg' : n <= 4 ? 'md' : 'sm';
      const numbers = display.stimuli.every((s) => s.kind === 'number');
      return (
        <View style={{ alignItems: 'center', gap: SPACE.md }}>
          {display.label ? (
            <T variant="caption" tone="accent">
              {display.label}
            </T>
          ) : null}
          {numbers ? (
            <Text
              style={{
                fontFamily: FONTS.displayBold,
                fontSize: Math.min(64, Math.floor((width - 48) / Math.max(3, n * 0.75))),
                color: t.text,
                letterSpacing: 6,
              }}
              adjustsFontSizeToFit
              numberOfLines={2}
              accessibilityLabel={display.stimuli.map((s) => (s.kind === 'number' ? s.value : '')).join(' ')}
            >
              {display.stimuli.map((s) => (s.kind === 'number' ? s.value : '')).join(' ')}
            </Text>
          ) : (
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: SPACE.md }}>
              {display.stimuli.map((s, i) => (
                <StimulusView key={i} stimulus={s} size={size} />
              ))}
            </View>
          )}
        </View>
      );
    }
    case 'grid': {
      const cells: Record<number, BoardCell> = {};
      for (const c of display.cells) cells[c.index] = { stimulus: c.stimulus, state: c.highlight ? 'highlight' : 'idle' };
      return <GridBoard rows={display.rows} cols={display.cols} cells={cells} />;
    }
    case 'text':
      return (
        <ScrollView
          style={{ maxHeight: 420, alignSelf: 'stretch' }}
          contentContainerStyle={{ padding: SPACE.lg, backgroundColor: t.surface, borderRadius: RADIUS.lg }}
        >
          <Text
            style={{
              fontFamily: FONTS.bodyMedium,
              fontSize: display.text.length > 160 ? 19 : 23,
              lineHeight: display.text.length > 160 ? 30 : 34,
              color: t.text,
            }}
          >
            {display.text}
          </Text>
        </ScrollView>
      );
  }
}
