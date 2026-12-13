import type { CategoryId, ExerciseTypeId, ModeId, PictogramGroup } from './core/types';

import type { CustomListKind } from './settings';

export type { CustomListKind };

export interface CategoryInfo {
  id: CategoryId;
  title: string;
  short: string;
  description: string;
  /** Nombre del icono SVG propio (ver ui/components/CategoryGlyph). */
  glyph: CategoryId;
}

export const CATEGORIES: Record<CategoryId, CategoryInfo> = {
  numbers: {
    id: 'numbers',
    title: 'Números',
    short: 'Dígitos, bloques y secuencias',
    description: 'Secuencias numéricas en orden exacto o inverso, números de distinta longitud, bloques y varias secuencias a la vez.',
    glyph: 'numbers',
  },
  colors: {
    id: 'colors',
    title: 'Colores',
    short: 'Tonos, patrones y combinaciones',
    description: 'Secuencias de colores, reconocimiento entre tonos parecidos, patrones de color en cuadrícula y combinaciones.',
    glyph: 'colors',
  },
  images: {
    id: 'images',
    title: 'Imágenes',
    short: 'Ilustraciones y figuras',
    description: 'Animales, objetos, frutas, vehículos, lugares y figuras geométricas: qué viste, dónde, en qué orden y cuáles se repitieron.',
    glyph: 'images',
  },
  words: {
    id: 'words',
    title: 'Palabras',
    short: 'Listas relacionadas o no',
    description: 'Listas de palabras relacionadas o sin relación: recuerdo libre, orden exacto y palabras que faltan.',
    glyph: 'words',
  },
  texts: {
    id: 'texts',
    title: 'Frases y textos',
    short: 'Frases, párrafos y detalles',
    description: 'Reconstruir frases, completar huecos, recordar datos de un párrafo y reconocer palabras clave.',
    glyph: 'texts',
  },
  animalsObjects: {
    id: 'animalsObjects',
    title: 'Animales y objetos',
    short: 'Asociaciones y características',
    description: 'Reconocimiento visual, parejas asociadas, secuencias, clasificación posterior y características de cada elemento.',
    glyph: 'animalsObjects',
  },
  spatial: {
    id: 'spatial',
    title: 'Memoria espacial',
    short: 'Posiciones, rutas y patrones',
    description: 'Patrones en cuadrícula, secuencias de posiciones, rutas y ubicaciones de elementos.',
    glyph: 'spatial',
  },
  mixed: {
    id: 'mixed',
    title: 'Memoria mixta',
    short: 'Todo a la vez',
    description: 'Números, colores, palabras, imágenes y posiciones combinados en un mismo ejercicio.',
    glyph: 'mixed',
  },
};

export interface ExerciseTypeInfo {
  id: ExerciseTypeId;
  category: CategoryId;
  title: string;
  description: string;
  /** ¿Admite recuerdo en orden inverso? */
  supportsReverse: boolean;
  /** ¿Admite presentación simultánea además de secuencial? */
  supportsSimultaneous: boolean;
  /** ¿Usa conjuntos de pictogramas configurables? */
  usesPictograms: boolean;
  /** Conjuntos de pictogramas por defecto. */
  defaultPictograms?: PictogramGroup[];
  usesWordRelation: boolean;
  /** Tipo de lista personalizada con la que puede entrenarse. */
  customListKind: CustomListKind | null;
  /** ¿Se puede intercalar tarea secundaria (multitarea)? */
  supportsMultitask: boolean;
}

function t(
  id: ExerciseTypeId,
  category: CategoryId,
  title: string,
  description: string,
  extra: Partial<Omit<ExerciseTypeInfo, 'id' | 'category' | 'title' | 'description'>> = {},
): ExerciseTypeInfo {
  return {
    id,
    category,
    title,
    description,
    supportsReverse: false,
    supportsSimultaneous: false,
    usesPictograms: false,
    usesWordRelation: false,
    customListKind: null,
    supportsMultitask: true,
    ...extra,
  };
}

export const EXERCISE_TYPES: Record<ExerciseTypeId, ExerciseTypeInfo> = {
  'num-sequence': t('num-sequence', 'numbers', 'Secuencia exacta', 'Dígitos uno a uno; escribe la secuencia completa en el mismo orden.', {
    supportsReverse: true,
    supportsSimultaneous: true,
    customListKind: 'numbers',
  }),
  'num-reverse': t('num-reverse', 'numbers', 'Orden inverso', 'Dígitos uno a uno; escríbelos del último al primero.', { customListKind: 'numbers' }),
  'num-random': t('num-random', 'numbers', 'Números de varias cifras', 'Números aleatorios de distinta longitud; recuérdalos en orden.', {
    supportsReverse: true,
    customListKind: 'numbers',
  }),
  'num-blocks': t('num-blocks', 'numbers', 'Bloques', 'La secuencia aparece agrupada en bloques; reconstrúyela entera.', { supportsReverse: true }),
  'num-multi': t('num-multi', 'numbers', 'Varias secuencias', 'Se presentan varias secuencias distintas; escribe cada una.', { supportsReverse: true }),

  'col-sequence': t('col-sequence', 'colors', 'Secuencia de colores', 'Colores uno a uno; reprodúcelos en orden.', { supportsReverse: true }),
  'col-recognition': t('col-recognition', 'colors', 'Reconocimiento', 'Memoriza un grupo de colores y encuéntralos entre tonos parecidos.', {
    supportsSimultaneous: true,
  }),
  'col-pattern': t('col-pattern', 'colors', 'Patrón de color', 'Una cuadrícula con colores en posiciones concretas; reprodúcela.'),
  'col-combos': t('col-combos', 'colors', 'Combinaciones', 'Parejas de colores; recuerda qué color acompañaba a cada uno.'),

  'img-recall': t('img-recall', 'images', 'Recordar imágenes', 'Memoriza las imágenes y selecciónalas entre otras.', {
    usesPictograms: true,
    supportsSimultaneous: true,
    defaultPictograms: ['animals', 'objects', 'fruits'],
  }),
  'img-repeat': t('img-repeat', 'images', 'Imágenes repetidas', 'Toca en cuanto aparezca una imagen que ya habías visto.', {
    usesPictograms: true,
    defaultPictograms: ['animals', 'objects', 'vehicles'],
    supportsMultitask: false,
  }),
  'img-position': t('img-position', 'images', 'Posición', 'Imágenes en una cuadrícula; devuelve cada una a su sitio.', {
    usesPictograms: true,
    defaultPictograms: ['fruits', 'objects'],
  }),
  'img-order': t('img-order', 'images', 'Orden de aparición', 'Imágenes una a una; ordénalas como aparecieron.', {
    usesPictograms: true,
    supportsReverse: true,
    defaultPictograms: ['vehicles', 'places'],
  }),
  'img-recognition': t('img-recognition', 'images', 'Entre distractores', 'Para cada imagen decide si la viste o no; los distractores se parecen.', {
    usesPictograms: true,
    defaultPictograms: ['shapes'],
  }),

  'word-free': t('word-free', 'words', 'Recuerdo libre', 'Memoriza la lista y escribe todas las palabras que recuerdes, en cualquier orden.', {
    usesWordRelation: true,
    supportsSimultaneous: true,
    customListKind: 'words',
  }),
  'word-order': t('word-order', 'words', 'Orden exacto', 'Memoriza la lista y ordénala exactamente.', {
    usesWordRelation: true,
    supportsReverse: true,
    customListKind: 'words',
  }),
  'word-missing': t('word-missing', 'words', 'Palabras que faltan', 'La lista vuelve a aparecer con huecos: elige qué palabra falta.', {
    usesWordRelation: true,
    customListKind: 'words',
  }),

  'text-phrase': t('text-phrase', 'texts', 'Reconstruir frase', 'Lee la frase y reconstrúyela palabra por palabra.', { customListKind: 'phrases' }),
  'text-cloze': t('text-cloze', 'texts', 'Completar frases', 'Lee la frase; después completa las palabras que faltan.', { customListKind: 'phrases' }),
  'text-paragraph': t('text-paragraph', 'texts', 'Datos de un párrafo', 'Lee un párrafo breve y responde a preguntas sobre sus detalles.', {
    supportsMultitask: false,
  }),
  'text-keywords': t('text-keywords', 'texts', 'Palabras clave', 'Lee un párrafo y señala qué palabras aparecían en él.', { supportsMultitask: false }),

  'ao-recognition': t('ao-recognition', 'animalsObjects', 'Reconocimiento visual', 'Memoriza animales y objetos; selecciónalos entre parecidos.', {
    usesPictograms: true,
    defaultPictograms: ['animals', 'objects'],
  }),
  'ao-association': t('ao-association', 'animalsObjects', 'Asociación', 'Cada animal va con un objeto: recuerda las parejas.', {
    usesPictograms: true,
    defaultPictograms: ['animals', 'objects'],
  }),
  'ao-sequence': t('ao-sequence', 'animalsObjects', 'Secuencia', 'Animales y objetos en sucesión; ordénalos.', {
    usesPictograms: true,
    supportsReverse: true,
    defaultPictograms: ['animals', 'objects'],
  }),
  'ao-classify': t('ao-classify', 'animalsObjects', 'Clasificación posterior', 'Tras verlos, selecciona solo los que vistas de una clase concreta.', {
    usesPictograms: true,
    defaultPictograms: ['animals', 'objects'],
  }),
  'ao-features': t('ao-features', 'animalsObjects', 'Características', 'Cada elemento aparece con un color; recuerda qué color tenía cada uno.', {
    usesPictograms: true,
    defaultPictograms: ['animals', 'objects'],
  }),

  'sp-pattern': t('sp-pattern', 'spatial', 'Patrón espacial', 'Se iluminan varias casillas a la vez; reprodúcelas.'),
  'sp-sequence': t('sp-sequence', 'spatial', 'Secuencia de posiciones', 'Las casillas se iluminan una a una; tócalas en el mismo orden.', {
    supportsReverse: true,
  }),
  'sp-route': t('sp-route', 'spatial', 'Rutas', 'Un recorrido avanza por casillas contiguas; repítelo.', { supportsReverse: true }),
  'sp-locations': t('sp-locations', 'spatial', 'Ubicaciones', 'Elementos repartidos en una cuadrícula; colócalos donde estaban.', {
    usesPictograms: true,
    defaultPictograms: ['objects', 'animals'],
  }),

  'mix-sequence': t('mix-sequence', 'mixed', 'Secuencia mixta', 'Números, colores, palabras, imágenes y posiciones en una misma secuencia.', {
    supportsReverse: true,
  }),
  'mix-locations': t('mix-locations', 'mixed', 'Cuadrícula mixta', 'Elementos de distinto tipo en una cuadrícula; recoloca cada uno.'),
};

export function typesOfCategory(category: CategoryId): ExerciseTypeInfo[] {
  return Object.values(EXERCISE_TYPES).filter((x) => x.category === category);
}

export interface ModeInfo {
  id: ModeId;
  title: string;
  short: string;
  description: string;
}

export const MODES: Record<ModeId, ModeInfo> = {
  free: {
    id: 'free',
    title: 'Entrenamiento libre',
    short: 'Tú decides cada parámetro',
    description: 'Elige categoría, ejercicio, cantidad, velocidad, tiempos y número de rondas.',
  },
  daily: {
    id: 'daily',
    title: 'Desafío diario',
    short: 'Nuevo cada día',
    description: 'Cinco ejercicios distintos generados para hoy, adaptados a tu nivel en cada categoría.',
  },
  progressive: {
    id: 'progressive',
    title: 'Modo progresivo',
    short: 'Sube nivel a nivel',
    description: 'Niveles consecutivos: supera cada nivel con un 80 % para pasar al siguiente. Tienes tres vidas.',
  },
  timeAttack: {
    id: 'timeAttack',
    title: 'Contrarreloj',
    short: 'Bajo presión',
    description: 'Tres minutos para resolver todos los ejercicios posibles con tiempo de respuesta reducido.',
  },
  endurance: {
    id: 'endurance',
    title: 'Resistencia',
    short: 'Sesiones largas',
    description: 'Veinte rondas seguidas. Al final verás si tu precisión se mantuvo o cayó con el cansancio.',
  },
  reverse: {
    id: 'reverse',
    title: 'Memoria inversa',
    short: 'Todo al revés',
    description: 'Secuencias de números, colores, posiciones, imágenes y palabras que debes recordar del final al principio.',
  },
  multitask: {
    id: 'multitask',
    title: 'Multitarea',
    short: 'Memoriza y decide a la vez',
    description: 'Mientras memorizas, responde a comprobaciones rápidas (¿es par?, ¿es correcta la suma?).',
  },
  mixed: {
    id: 'mixed',
    title: 'Modo mixto',
    short: 'Categorías combinadas',
    description: 'Cada ronda cambia de categoría e incluye ejercicios de memoria mixta.',
  },
  assessment: {
    id: 'assessment',
    title: 'Evaluación',
    short: 'Batería estandarizada',
    description: 'Batería fija de ocho pruebas con parámetros constantes para comparar tu evolución. No es una medida clínica.',
  },
};
