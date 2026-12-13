/** Preferencias del usuario y su validación. */
export type ThemePreference = 'system' | 'light' | 'dark';

export interface AppSettings {
  theme: ThemePreference;
  sounds: boolean;
  haptics: boolean;
  animations: boolean;
  /** Velocidad de exposición automática según el rendimiento. */
  autoSpeed: boolean;
  /** Rondas por sesión por defecto (duración de sesión). */
  defaultRounds: number;
  dailyGoalRounds: number;
  dailyGoalMinutes: number;
  displayName: string;
  onboarded: boolean;
}

export const DEFAULT_SETTINGS: AppSettings = {
  theme: 'system',
  sounds: true,
  haptics: true,
  animations: true,
  autoSpeed: true,
  defaultRounds: 5,
  dailyGoalRounds: 8,
  dailyGoalMinutes: 5,
  displayName: '',
  onboarded: false,
};

function intIn(v: unknown, min: number, max: number, fallback: number): number {
  return typeof v === 'number' && Number.isFinite(v) ? Math.max(min, Math.min(max, Math.round(v))) : fallback;
}
function bool(v: unknown, fallback: boolean): boolean {
  return typeof v === 'boolean' ? v : fallback;
}

/** Acepta cualquier valor (p.ej. JSON leído de disco) y devuelve ajustes válidos. */
export function sanitizeSettings(raw: unknown): AppSettings {
  const r = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>;
  const d = DEFAULT_SETTINGS;
  return {
    theme: r.theme === 'light' || r.theme === 'dark' || r.theme === 'system' ? r.theme : d.theme,
    sounds: bool(r.sounds, d.sounds),
    haptics: bool(r.haptics, d.haptics),
    animations: bool(r.animations, d.animations),
    autoSpeed: bool(r.autoSpeed, d.autoSpeed),
    defaultRounds: intIn(r.defaultRounds, 1, 30, d.defaultRounds),
    dailyGoalRounds: intIn(r.dailyGoalRounds, 1, 50, d.dailyGoalRounds),
    dailyGoalMinutes: intIn(r.dailyGoalMinutes, 0, 120, d.dailyGoalMinutes),
    displayName: typeof r.displayName === 'string' ? r.displayName.trim().slice(0, 40) : d.displayName,
    onboarded: bool(r.onboarded, d.onboarded),
  };
}

// --- Listas personalizadas ----------------------------------------------------

export type CustomListKind = 'numbers' | 'words' | 'phrases';

export interface CustomList {
  id: string;
  name: string;
  kind: CustomListKind;
  items: string[];
  createdAt: number;
  updatedAt: number;
}

export const CUSTOM_LIST_LIMITS = { minItems: 2, maxItems: 200, maxItemLength: { numbers: 12, words: 30, phrases: 220 }, maxNameLength: 40 } as const;

/**
 * Convierte el texto introducido en elementos de la lista.
 * - números: separados por espacios, comas, saltos de línea o punto y coma.
 * - palabras: separadas por comas o saltos de línea.
 * - frases: una por línea.
 */
export function parseListInput(kind: CustomListKind, text: string): string[] {
  const parts =
    kind === 'numbers' ? text.split(/[\s,;]+/) : kind === 'words' ? text.split(/[,\n;]+/) : text.split(/\n+/);
  return parts.map((p) => p.trim().replace(/\s+/g, ' ')).filter(Boolean);
}

export interface ListValidation {
  ok: boolean;
  errors: string[];
  items: string[];
}

export function validateCustomList(kind: CustomListKind, name: string, items: readonly string[]): ListValidation {
  const errors: string[] = [];
  const cleanName = name.trim();
  if (!cleanName) errors.push('Ponle un nombre a la lista.');
  if (cleanName.length > CUSTOM_LIST_LIMITS.maxNameLength) errors.push(`El nombre no puede superar ${CUSTOM_LIST_LIMITS.maxNameLength} caracteres.`);
  if (items.length < CUSTOM_LIST_LIMITS.minItems) errors.push(`Añade al menos ${CUSTOM_LIST_LIMITS.minItems} elementos.`);
  if (items.length > CUSTOM_LIST_LIMITS.maxItems) errors.push(`Máximo ${CUSTOM_LIST_LIMITS.maxItems} elementos.`);
  const maxLen = CUSTOM_LIST_LIMITS.maxItemLength[kind];
  const tooLong = items.filter((i) => i.length > maxLen);
  if (tooLong.length) errors.push(`${tooLong.length} elemento(s) superan ${maxLen} caracteres.`);
  if (kind === 'numbers') {
    const invalid = items.filter((i) => !/^\d+$/.test(i));
    if (invalid.length) errors.push(`Solo se admiten números enteros sin signo (revisa: ${invalid.slice(0, 3).join(', ')}).`);
  }
  if (kind === 'words') {
    const invalid = items.filter((i) => !/^[\p{L}][\p{L}\s'-]*$/u.test(i));
    if (invalid.length) errors.push(`Las palabras solo pueden contener letras (revisa: ${invalid.slice(0, 3).join(', ')}).`);
  }
  if (kind === 'phrases') {
    const short = items.filter((i) => i.split(/\s+/).length < 3);
    if (short.length) errors.push('Cada frase debe tener al menos 3 palabras.');
  }
  return { ok: errors.length === 0, errors, items: items.slice() };
}
