/**
 * Modelo de dominio de NeuroMemory. Sin dependencias de React ni de almacenamiento:
 * todo lo que hay aquí es TypeScript puro y está cubierto por pruebas.
 */

export const CATEGORY_IDS = [
  'numbers',
  'colors',
  'images',
  'words',
  'texts',
  'animalsObjects',
  'spatial',
  'mixed',
] as const;
export type CategoryId = (typeof CATEGORY_IDS)[number];

export const MODE_IDS = [
  'free',
  'daily',
  'progressive',
  'timeAttack',
  'endurance',
  'reverse',
  'multitask',
  'mixed',
  'assessment',
] as const;
export type ModeId = (typeof MODE_IDS)[number];

export const EXERCISE_TYPE_IDS = [
  // Números
  'num-sequence',
  'num-reverse',
  'num-random',
  'num-blocks',
  'num-multi',
  // Colores
  'col-sequence',
  'col-recognition',
  'col-pattern',
  'col-combos',
  // Imágenes
  'img-recall',
  'img-repeat',
  'img-position',
  'img-order',
  'img-recognition',
  // Palabras
  'word-free',
  'word-order',
  'word-missing',
  // Frases y textos
  'text-phrase',
  'text-cloze',
  'text-paragraph',
  'text-keywords',
  // Animales y objetos
  'ao-recognition',
  'ao-association',
  'ao-sequence',
  'ao-classify',
  'ao-features',
  // Espacial
  'sp-pattern',
  'sp-sequence',
  'sp-route',
  'sp-locations',
  // Mixta
  'mix-sequence',
  'mix-locations',
] as const;
export type ExerciseTypeId = (typeof EXERCISE_TYPE_IDS)[number];

export type RecallOrder = 'forward' | 'reverse';
export type PresentationOrder = 'sequential' | 'simultaneous';
export type WordRelation = 'related' | 'unrelated';

export const PICTOGRAM_GROUPS = [
  'animals',
  'objects',
  'fruits',
  'vehicles',
  'places',
  'shapes',
] as const;
export type PictogramGroup = (typeof PICTOGRAM_GROUPS)[number];

/** Parámetros cuantitativos de dificultad. */
export interface DifficultyParams {
  level: number;
  /** Elementos a memorizar. */
  itemCount: number;
  /** Tiempo de exposición de cada elemento (ms). */
  exposureMs: number;
  /** Pausa en blanco entre elementos (ms). */
  isiMs: number;
  /** Tiempo máximo para responder (ms). `null` = sin límite. */
  responseTimeLimitMs: number | null;
  /** Intervalo entre fin de la presentación y el recuerdo (ms). */
  retentionDelayMs: number;
  /** 0 = distractores muy distintos · 1 = distractores muy parecidos. */
  distractorSimilarity: number;
  /** Cantidad de información simultánea (bloques, secuencias, cuadrícula). */
  simultaneous: number;
  /** 0..1 complejidad de los elementos (longitud de números, palabras largas…). */
  complexity: number;
}

/** Opciones cualitativas de un ejercicio (no dependen del nivel). */
export interface ExerciseOptions {
  recallOrder: RecallOrder;
  presentationOrder: PresentationOrder;
  pictogramGroups: PictogramGroup[];
  wordRelation: WordRelation;
  /** Tarea secundaria intercalada (modo multitarea). */
  multitask: boolean;
  /** Elementos de una lista personalizada (si se entrena con una). */
  customItems: string[] | null;
  customListId: string | null;
}

export interface ExerciseSpec {
  typeId: ExerciseTypeId;
  params: DifficultyParams;
  options: ExerciseOptions;
  seed: number;
}

// ---------------------------------------------------------------------------
// Estímulos
// ---------------------------------------------------------------------------

export type Stimulus =
  | { kind: 'number'; key: string; value: string }
  | { kind: 'color'; key: string; colorId: string; hex: string; name: string }
  | { kind: 'image'; key: string; pictogramId: string }
  | { kind: 'word'; key: string; text: string }
  | { kind: 'cell'; key: string; index: number }
  | { kind: 'pair'; key: string; a: Stimulus; b: Stimulus }
  /** Elemento con un atributo (p.ej. pictograma sobre tarjeta de color). */
  | { kind: 'card'; key: string; item: Stimulus; tint: Stimulus & { kind: 'color' } };

export interface GridCellDisplay {
  index: number;
  stimulus?: Stimulus;
  highlight?: boolean;
}

export type Display =
  | { type: 'single'; stimulus: Stimulus }
  | { type: 'row'; stimuli: Stimulus[]; label?: string }
  | { type: 'grid'; rows: number; cols: number; cells: GridCellDisplay[] }
  | { type: 'text'; text: string };

/** Tarea secundaria del modo multitarea: juicio verdadero/falso rápido. */
export interface SecondaryProbe {
  prompt: string;
  answer: boolean;
  windowMs: number;
}

export interface PresentationStep {
  display: Display;
  durationMs: number;
  gapMs: number;
  /** Tarea secundaria que aparece tras este paso. */
  secondary?: SecondaryProbe;
}

// ---------------------------------------------------------------------------
// Tareas de recuerdo y respuestas
// ---------------------------------------------------------------------------

export interface Question {
  prompt: string;
  /** Estímulo de referencia (p.ej. el animal por el que se pregunta). */
  cue?: Stimulus;
  options: Stimulus[];
  answerKey: string;
}

export type RecallTask =
  | {
      type: 'keypad';
      /** Respuesta esperada por grupo (ya en el orden pedido). */
      expectedGroups: string[];
      prompts: string[];
      /** true si cada grupo es una lista de números separados (num-random). */
      tokenized: boolean;
    }
  | { type: 'ordered-pick'; options: Stimulus[]; expectedKeys: string[]; allowRepeats: boolean }
  | { type: 'set-select'; options: Stimulus[]; expectedKeys: string[]; prompt: string }
  | { type: 'grid'; rows: number; cols: number; ordered: boolean; expectedCells: number[] }
  | {
      type: 'grid-place';
      rows: number;
      cols: number;
      palette: Stimulus[];
      /** índice de celda → clave del estímulo esperado */
      expected: Record<number, string>;
    }
  | { type: 'probes'; probes: Array<{ stimulus: Stimulus; wasShown: boolean }> }
  | { type: 'text-recall'; expectedWords: string[]; ordered: boolean }
  | { type: 'questions'; questions: Question[] }
  /** Las respuestas se recogen durante la presentación. */
  | { type: 'repeat-detect'; repeatSteps: number[] };

export type RecallResponse =
  | { type: 'keypad'; groups: string[] }
  | { type: 'ordered-pick'; keys: string[] }
  | { type: 'set-select'; keys: string[] }
  | { type: 'grid'; cells: number[] }
  | { type: 'grid-place'; placement: Record<number, string> }
  | { type: 'probes'; answers: Array<boolean | null> }
  | { type: 'text-recall'; words: string[] }
  | { type: 'questions'; answers: Array<string | null> }
  | { type: 'repeat-detect'; tappedSteps: number[] };

export interface Exercise {
  spec: ExerciseSpec;
  category: CategoryId;
  title: string;
  instructions: string;
  recallPrompt: string;
  steps: PresentationStep[];
  recall: RecallTask;
}

// ---------------------------------------------------------------------------
// Evaluación
// ---------------------------------------------------------------------------

export type ItemStatus =
  | 'correct'
  /** Elemento recordado pero en una posición equivocada. */
  | 'misplaced'
  /** Elemento que no se recordó. */
  | 'omitted'
  /** Elemento que no estaba en lo presentado. */
  | 'intrusion'
  /** Respuesta incorrecta en un ítem con respuesta única. */
  | 'wrong';

export interface EvaluatedItem {
  position: number;
  expected: string | null;
  given: string | null;
  status: ItemStatus;
}

export interface Evaluation {
  /** 0..1 */
  accuracy: number;
  total: number;
  correct: number;
  misplaced: number;
  omitted: number;
  intrusions: number;
  wrong: number;
  /** errores totales = misplaced + omitted + intrusions + wrong */
  errors: number;
  items: EvaluatedItem[];
}

export interface SecondaryResult {
  total: number;
  correct: number;
  missed: number;
  accuracy: number;
}

export interface RoundResult {
  evaluation: Evaluation;
  secondary: SecondaryResult | null;
  responseTimeMs: number;
  timedOut: boolean;
  score: number;
}
