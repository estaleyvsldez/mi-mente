import { type ReactNode } from 'react';
import {
  ActivityIndicator,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  View,
  type StyleProp,
  type TextProps,
  type TextStyle,
  type ViewStyle,
} from 'react-native';
import { router } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { haptic } from '../feedback';
import { useTheme } from '../theme/ThemeContext';
import { RADIUS, SPACE, TYPE } from '../theme/tokens';
import { Icon, type IconName } from './Icon';

// ---------------------------------------------------------------------------
// Texto
// ---------------------------------------------------------------------------

export type TextVariant = keyof typeof TYPE;
export type TextTone = 'default' | 'muted' | 'faint' | 'accent' | 'ion' | 'success' | 'danger' | 'onAccent';

export function T({
  variant = 'body',
  tone = 'default',
  style,
  ...rest
}: TextProps & {
  variant?: TextVariant;
  tone?: TextTone;
  style?: StyleProp<TextStyle>;
}) {
  const t = useTheme();
  const color = {
    default: t.text,
    muted: t.textMuted,
    faint: t.textFaint,
    accent: t.accent,
    ion: t.ion,
    success: t.success,
    danger: t.danger,
    onAccent: t.accentText,
  }[tone];
  return <Text {...rest} style={[TYPE[variant], { color }, style]} maxFontSizeMultiplier={1.6} />;
}

// ---------------------------------------------------------------------------
// Pantalla
// ---------------------------------------------------------------------------

interface ScreenProps {
  title?: string;
  subtitle?: string;
  back?: boolean;
  onBack?: () => void;
  right?: ReactNode;
  children: ReactNode;
  scroll?: boolean;
  padded?: boolean;
  footer?: ReactNode;
  /** Espacio inferior extra (pantallas con barra de pestañas). */
  tabBarSpace?: boolean;
}

export function Screen({ title, subtitle, back, onBack, right, children, scroll = true, padded = true, footer, tabBarSpace }: ScreenProps) {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  const header =
    title || back || right ? (
      <View style={[styles.header, { paddingTop: insets.top + SPACE.sm }]}>
        <View style={styles.headerRow}>
          {back ? <IconButton icon="back" label="Volver" onPress={onBack ?? (() => (router.canGoBack() ? router.back() : router.replace('/')))} /> : null}
          <View style={{ flex: 1 }} />
          {right}
        </View>
        {title ? (
          <T variant="title" accessibilityRole="header" style={{ marginTop: back || right ? SPACE.sm : 0 }}>
            {title}
          </T>
        ) : null}
        {subtitle ? (
          <T tone="muted" style={{ marginTop: 4 }}>
            {subtitle}
          </T>
        ) : null}
      </View>
    ) : (
      <View style={{ height: insets.top }} />
    );
  const contentStyle = [
    padded && { paddingHorizontal: SPACE.lg },
    {
      paddingBottom: (tabBarSpace ? 24 : insets.bottom + 24) + (footer ? 0 : 0),
    },
  ];
  return (
    <View style={{ flex: 1, backgroundColor: t.bg }}>
      {scroll ? (
        <ScrollView contentContainerStyle={contentStyle} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
          {header}
          {children}
        </ScrollView>
      ) : (
        <View style={[{ flex: 1 }, padded && { paddingHorizontal: SPACE.lg }]}>
          {header}
          {children}
        </View>
      )}
      {footer ? (
        <View
          style={{
            paddingHorizontal: SPACE.lg,
            paddingTop: SPACE.md,
            paddingBottom: insets.bottom + SPACE.md,
            backgroundColor: t.bg,
            borderTopWidth: StyleSheet.hairlineWidth,
            borderTopColor: t.border,
          }}
        >
          {footer}
        </View>
      ) : null}
    </View>
  );
}

// ---------------------------------------------------------------------------
// Botones
// ---------------------------------------------------------------------------

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';

export function Button({
  label,
  onPress,
  variant = 'primary',
  icon,
  disabled,
  loading,
  size = 'lg',
  style,
  accessibilityHint,
}: {
  label: string;
  onPress: () => void;
  variant?: ButtonVariant;
  icon?: IconName;
  disabled?: boolean;
  loading?: boolean;
  size?: 'md' | 'lg';
  style?: StyleProp<ViewStyle>;
  accessibilityHint?: string;
}) {
  const t = useTheme();
  const bg = {
    primary: t.accent,
    secondary: t.surfaceAlt,
    ghost: 'transparent',
    danger: t.dangerSoft,
  }[variant];
  const fg = {
    primary: t.accentText,
    secondary: t.text,
    ghost: t.text,
    danger: t.danger,
  }[variant];
  const inactive = disabled || loading;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: !!inactive, busy: !!loading }}
      disabled={inactive}
      onPress={() => {
        haptic('light');
        onPress();
      }}
      style={({ pressed }) => [
        styles.button,
        {
          backgroundColor: bg,
          minHeight: size === 'lg' ? 54 : 44,
          opacity: inactive ? 0.45 : pressed ? 0.85 : 1,
          transform: [{ scale: pressed ? 0.985 : 1 }],
        },
        variant === 'ghost' && { borderWidth: 1, borderColor: t.border },
        style,
      ]}
    >
      {loading ? <ActivityIndicator color={fg} /> : icon ? <Icon name={icon} size={20} color={fg} /> : null}
      <Text style={[TYPE.bodyStrong, { color: fg, fontSize: size === 'lg' ? 16 : 15 }]} maxFontSizeMultiplier={1.4}>
        {label}
      </Text>
    </Pressable>
  );
}

export function IconButton({ icon, label, onPress, color, size = 40 }: { icon: IconName; label: string; onPress: () => void; color?: string; size?: number }) {
  const t = useTheme();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      hitSlop={8}
      style={({ pressed }) => [
        styles.iconButton,
        {
          width: size,
          height: size,
          backgroundColor: pressed ? t.surfaceAlt : t.surface,
          borderColor: t.border,
        },
      ]}
    >
      <Icon name={icon} size={20} color={color ?? t.text} />
    </Pressable>
  );
}

// ---------------------------------------------------------------------------
// Contenedores
// ---------------------------------------------------------------------------

export function Card({
  children,
  onPress,
  style,
  accessibilityLabel,
  accent,
}: {
  children: ReactNode;
  onPress?: () => void;
  style?: StyleProp<ViewStyle>;
  accessibilityLabel?: string;
  accent?: string;
}) {
  const t = useTheme();
  const base = [styles.card, { backgroundColor: t.surface, borderColor: accent ?? t.border }, style];
  if (!onPress) return <View style={base}>{children}</View>;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      onPress={() => {
        haptic('selection');
        onPress();
      }}
      style={({ pressed }) => [
        base,
        {
          opacity: pressed ? 0.88 : 1,
          transform: [{ scale: pressed ? 0.99 : 1 }],
        },
      ]}
    >
      {children}
    </Pressable>
  );
}

export function Section({ title, action, children, style }: { title: string; action?: ReactNode; children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return (
    <View style={[{ marginTop: SPACE.xl }, style]}>
      <View style={styles.sectionHeader}>
        <T variant="caption" tone="muted" accessibilityRole="header">
          {title}
        </T>
        {action}
      </View>
      {children}
    </View>
  );
}

export function Row({ children, style, gap = SPACE.md }: { children: ReactNode; style?: StyleProp<ViewStyle>; gap?: number }) {
  return <View style={[{ flexDirection: 'row', alignItems: 'center', gap }, style]}>{children}</View>;
}

export function Divider() {
  const t = useTheme();
  return (
    <View
      style={{
        height: StyleSheet.hairlineWidth,
        backgroundColor: t.border,
        marginVertical: SPACE.sm,
      }}
    />
  );
}

// ---------------------------------------------------------------------------
// Controles
// ---------------------------------------------------------------------------

export function Segmented<V extends string | number>({
  options,
  value,
  onChange,
  label,
}: {
  options: Array<{ value: V; label: string }>;
  value: V;
  onChange: (v: V) => void;
  label: string;
}) {
  const t = useTheme();
  return (
    <View accessibilityRole="radiogroup" accessibilityLabel={label} style={[styles.segmented, { backgroundColor: t.surfaceAlt }]}>
      {options.map((o) => {
        const active = o.value === value;
        return (
          <Pressable
            key={String(o.value)}
            accessibilityRole="radio"
            accessibilityState={{ selected: active }}
            accessibilityLabel={o.label}
            onPress={() => {
              haptic('selection');
              onChange(o.value);
            }}
            style={[
              styles.segment,
              active && {
                backgroundColor: t.surfaceRaised,
                borderColor: t.borderStrong,
                borderWidth: StyleSheet.hairlineWidth,
              },
            ]}
          >
            <Text
              numberOfLines={1}
              style={[
                TYPE.small,
                {
                  fontFamily: active ? 'Inter_600SemiBold' : 'Inter_500Medium',
                  color: active ? t.text : t.textMuted,
                },
              ]}
              maxFontSizeMultiplier={1.3}
            >
              {o.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

export function ChipGroup<V extends string>({
  options,
  selected,
  onToggle,
  label,
  horizontal,
}: {
  options: Array<{ value: V; label: string }>;
  selected: readonly V[];
  onToggle: (v: V) => void;
  label: string;
  /** Una sola fila desplazable en lugar de varias filas. */
  horizontal?: boolean;
}) {
  const t = useTheme();
  const chips = options.map((o) => {
    const on = selected.includes(o.value);
    return (
      <Pressable
        key={o.value}
        accessibilityRole="checkbox"
        accessibilityState={{ checked: on }}
        accessibilityLabel={o.label}
        onPress={() => {
          haptic('selection');
          onToggle(o.value);
        }}
        style={[
          styles.chip,
          {
            backgroundColor: on ? t.accentSoft : t.surface,
            borderColor: on ? t.accent : t.border,
          },
        ]}
      >
        {on ? <Icon name="check" size={14} color={t.accent} strokeWidth={2.4} /> : null}
        <T
          variant="small"
          style={{
            color: on ? t.accent : t.text,
            fontFamily: 'Inter_500Medium',
          }}
        >
          {o.label}
        </T>
      </Pressable>
    );
  });
  if (horizontal) {
    return (
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        accessibilityLabel={label}
        contentContainerStyle={{ gap: SPACE.sm, paddingHorizontal: SPACE.lg }}
        style={{ marginHorizontal: -SPACE.lg }}
      >
        {chips}
      </ScrollView>
    );
  }
  return (
    <View accessibilityLabel={label} style={{ flexDirection: 'row', flexWrap: 'wrap', gap: SPACE.sm }}>
      {chips}
    </View>
  );
}

export function Stepper({
  label,
  value,
  onChange,
  min,
  max,
  step = 1,
  format = (v: number) => String(v),
  hint,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  min: number;
  max: number;
  step?: number;
  format?: (v: number) => string;
  hint?: string;
}) {
  const t = useTheme();
  const set = (v: number) => {
    const clamped = Math.max(min, Math.min(max, Math.round(v / step) * step));
    if (clamped !== value) {
      haptic('selection');
      onChange(Number(clamped.toFixed(3)));
    }
  };
  return (
    <View
      style={styles.stepper}
      accessible
      accessibilityRole="adjustable"
      accessibilityLabel={label}
      accessibilityValue={{ text: format(value) }}
      accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]}
      onAccessibilityAction={(e) => set(e.nativeEvent.actionName === 'increment' ? value + step : value - step)}
    >
      <View style={{ flex: 1 }}>
        <T variant="bodyStrong">{label}</T>
        {hint ? (
          <T variant="small" tone="muted">
            {hint}
          </T>
        ) : null}
      </View>
      <Row gap={SPACE.sm}>
        <Pressable
          accessibilityLabel={`Reducir ${label}`}
          onPress={() => set(value - step)}
          disabled={value <= min}
          style={[styles.stepButton, { backgroundColor: t.surfaceAlt, opacity: value <= min ? 0.35 : 1 }]}
        >
          <Icon name="minus" size={18} />
        </Pressable>
        <T
          variant="subheading"
          style={{
            minWidth: 64,
            textAlign: 'center',
            fontFamily: 'SpaceGrotesk_600SemiBold',
          }}
        >
          {format(value)}
        </T>
        <Pressable
          accessibilityLabel={`Aumentar ${label}`}
          onPress={() => set(value + step)}
          disabled={value >= max}
          style={[styles.stepButton, { backgroundColor: t.surfaceAlt, opacity: value >= max ? 0.35 : 1 }]}
        >
          <Icon name="plus" size={18} />
        </Pressable>
      </Row>
    </View>
  );
}

export function ToggleRow({ label, hint, value, onChange }: { label: string; hint?: string; value: boolean; onChange: (v: boolean) => void }) {
  const t = useTheme();
  return (
    <View style={styles.stepper}>
      <View style={{ flex: 1, paddingRight: SPACE.md }}>
        <T variant="bodyStrong">{label}</T>
        {hint ? (
          <T variant="small" tone="muted">
            {hint}
          </T>
        ) : null}
      </View>
      <Switch
        accessibilityLabel={label}
        value={value}
        onValueChange={(v) => {
          haptic('selection');
          onChange(v);
        }}
        trackColor={{ true: t.accent, false: t.surfaceAlt }}
        thumbColor="#FFFFFF"
        // react-native-web usa una prop propia para el pulgar activo (solo afecta a la vista web).
        {...(Platform.OS === 'web' ? ({ activeThumbColor: '#FFFFFF' } as object) : null)}
      />
    </View>
  );
}

export function ListRow({
  title,
  subtitle,
  left,
  right,
  onPress,
  chevron = true,
}: {
  title: string;
  subtitle?: string;
  left?: ReactNode;
  right?: ReactNode;
  onPress?: () => void;
  chevron?: boolean;
}) {
  const t = useTheme();
  const content = (
    <>
      {left}
      <View style={{ flex: 1 }}>
        <T variant="bodyStrong" numberOfLines={1}>
          {title}
        </T>
        {subtitle ? (
          <T variant="small" tone="muted" numberOfLines={2}>
            {subtitle}
          </T>
        ) : null}
      </View>
      {right}
      {onPress && chevron ? <Icon name="chevron" size={18} color={t.textFaint} /> : null}
    </>
  );
  if (!onPress) return <View style={styles.listRow}>{content}</View>;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={subtitle ? `${title}. ${subtitle}` : title}
      onPress={onPress}
      style={({ pressed }) => [styles.listRow, { opacity: pressed ? 0.7 : 1 }]}
    >
      {content}
    </Pressable>
  );
}

export function Pill({ label, tone = 'default' }: { label: string; tone?: 'default' | 'accent' | 'success' | 'danger' | 'ion' }) {
  const t = useTheme();
  const bg = {
    default: t.surfaceAlt,
    accent: t.accentSoft,
    success: t.successSoft,
    danger: t.dangerSoft,
    ion: t.ionSoft,
  }[tone];
  const fg = {
    default: t.textMuted,
    accent: t.accent,
    success: t.success,
    danger: t.danger,
    ion: t.ion,
  }[tone];
  return (
    <View
      style={{
        backgroundColor: bg,
        borderRadius: RADIUS.pill,
        paddingHorizontal: 10,
        paddingVertical: 4,
        alignSelf: 'flex-start',
      }}
    >
      <Text style={[TYPE.small, { color: fg, fontFamily: 'Inter_600SemiBold', fontSize: 12 }]} maxFontSizeMultiplier={1.3}>
        {label}
      </Text>
    </View>
  );
}

export function EmptyState({ icon, title, body, action }: { icon: IconName; title: string; body: string; action?: ReactNode }) {
  const t = useTheme();
  return (
    <View
      style={{
        alignItems: 'center',
        paddingVertical: SPACE.xxl,
        paddingHorizontal: SPACE.lg,
        gap: SPACE.sm,
      }}
    >
      <View
        style={{
          width: 56,
          height: 56,
          borderRadius: 28,
          backgroundColor: t.surfaceAlt,
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <Icon name={icon} size={26} color={t.textMuted} />
      </View>
      <T variant="subheading" style={{ textAlign: 'center' }}>
        {title}
      </T>
      <T tone="muted" style={{ textAlign: 'center' }}>
        {body}
      </T>
      {action ? <View style={{ marginTop: SPACE.md, alignSelf: 'stretch' }}>{action}</View> : null}
    </View>
  );
}

export function Metric({ label, value, hint, tone = 'default' }: { label: string; value: string; hint?: string; tone?: TextTone }) {
  return (
    <View style={{ flex: 1, minWidth: 0 }} accessible accessibilityLabel={`${label}: ${value}${hint ? `. ${hint}` : ''}`}>
      <T variant="caption" tone="muted" numberOfLines={1}>
        {label}
      </T>
      <T variant="metric" tone={tone} style={{ marginTop: 4 }} numberOfLines={1} adjustsFontSizeToFit>
        {value}
      </T>
      {hint ? (
        <T variant="small" tone="faint" numberOfLines={1}>
          {hint}
        </T>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  header: { paddingBottom: SPACE.lg },
  headerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    minHeight: 40,
    gap: SPACE.sm,
  },
  button: {
    borderRadius: RADIUS.md,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: SPACE.sm,
    paddingHorizontal: SPACE.lg,
  },
  iconButton: {
    borderRadius: RADIUS.pill,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: StyleSheet.hairlineWidth,
  },
  card: {
    borderRadius: RADIUS.lg,
    borderWidth: StyleSheet.hairlineWidth,
    padding: SPACE.lg,
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: SPACE.sm,
  },
  segmented: {
    flexDirection: 'row',
    borderRadius: RADIUS.md,
    padding: 3,
    gap: 2,
  },
  segment: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 9,
    paddingHorizontal: 4,
    borderRadius: RADIUS.sm,
    borderColor: 'transparent',
  },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    borderWidth: 1,
    borderRadius: RADIUS.pill,
    paddingHorizontal: 12,
    paddingVertical: 8,
    minHeight: 36,
  },
  stepper: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: SPACE.sm,
    gap: SPACE.md,
    minHeight: 52,
  },
  stepButton: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
  },
  listRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACE.md,
    paddingVertical: SPACE.md,
    minHeight: 52,
  },
});
