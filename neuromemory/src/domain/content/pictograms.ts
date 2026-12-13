import type { Rng } from '../core/rng';
import type { PictogramGroup, Stimulus } from '../core/types';
import { getColor } from './colors';

/**
 * Pictogramas: ilustraciones del sistema (emoji, renderizados por iOS con su
 * tipografía de color) y figuras geométricas vectoriales (SVG propio).
 * `family` agrupa elementos parecidos para generar distractores similares.
 */
export type ShapeKind =
  | 'circle'
  | 'square'
  | 'triangle'
  | 'diamond'
  | 'star'
  | 'hexagon'
  | 'cross'
  | 'ring';

export interface PictogramDef {
  id: string;
  label: string;
  group: PictogramGroup;
  family: string;
  glyph?: string;
  shape?: { kind: ShapeKind; colorId: string };
}

type Row = [id: string, glyph: string, label: string, family: string];

function build(group: PictogramGroup, rows: Row[]): PictogramDef[] {
  return rows.map(([id, glyph, label, family]) => ({ id: `${group}.${id}`, glyph, label, group, family }));
}

const ANIMALS = build('animals', [
  ['dog', '🐕', 'Perro', 'domestic'],
  ['cat', '🐈', 'Gato', 'domestic'],
  ['horse', '🐎', 'Caballo', 'farm'],
  ['cow', '🐄', 'Vaca', 'farm'],
  ['pig', '🐖', 'Cerdo', 'farm'],
  ['sheep', '🐑', 'Oveja', 'farm'],
  ['goat', '🐐', 'Cabra', 'farm'],
  ['rabbit', '🐇', 'Conejo', 'domestic'],
  ['mouse', '🐁', 'Ratón', 'domestic'],
  ['elephant', '🐘', 'Elefante', 'wild'],
  ['giraffe', '🦒', 'Jirafa', 'wild'],
  ['zebra', '🦓', 'Cebra', 'wild'],
  ['lion', '🦁', 'León', 'wild'],
  ['tiger', '🐅', 'Tigre', 'wild'],
  ['leopard', '🐆', 'Leopardo', 'wild'],
  ['bear', '🐻', 'Oso', 'wild'],
  ['monkey', '🐒', 'Mono', 'wild'],
  ['camel', '🐫', 'Camello', 'wild'],
  ['rhino', '🦏', 'Rinoceronte', 'wild'],
  ['kangaroo', '🦘', 'Canguro', 'wild'],
  ['eagle', '🦅', 'Águila', 'bird'],
  ['owl', '🦉', 'Búho', 'bird'],
  ['parrot', '🦜', 'Loro', 'bird'],
  ['penguin', '🐧', 'Pingüino', 'bird'],
  ['duck', '🦆', 'Pato', 'bird'],
  ['swan', '🦢', 'Cisne', 'bird'],
  ['flamingo', '🦩', 'Flamenco', 'bird'],
  ['rooster', '🐓', 'Gallo', 'bird'],
  ['whale', '🐋', 'Ballena', 'sea'],
  ['dolphin', '🐬', 'Delfín', 'sea'],
  ['shark', '🦈', 'Tiburón', 'sea'],
  ['octopus', '🐙', 'Pulpo', 'sea'],
  ['fish', '🐟', 'Pez', 'sea'],
  ['crab', '🦀', 'Cangrejo', 'sea'],
  ['turtle', '🐢', 'Tortuga', 'reptile'],
  ['snake', '🐍', 'Serpiente', 'reptile'],
  ['crocodile', '🐊', 'Cocodrilo', 'reptile'],
  ['frog', '🐸', 'Rana', 'reptile'],
  ['butterfly', '🦋', 'Mariposa', 'insect'],
  ['bee', '🐝', 'Abeja', 'insect'],
  ['ladybug', '🐞', 'Mariquita', 'insect'],
  ['snail', '🐌', 'Caracol', 'insect'],
]);

const OBJECTS = build('objects', [
  ['key', '🔑', 'Llave', 'tool'],
  ['hammer', '🔨', 'Martillo', 'tool'],
  ['scissors', '✂️', 'Tijeras', 'tool'],
  ['wrench', '🔧', 'Llave inglesa', 'tool'],
  ['saw', '🪚', 'Sierra', 'tool'],
  ['lamp', '💡', 'Bombilla', 'home'],
  ['chair', '🪑', 'Silla', 'home'],
  ['bed', '🛏️', 'Cama', 'home'],
  ['clock', '⏰', 'Despertador', 'home'],
  ['umbrella', '☂️', 'Paraguas', 'home'],
  ['candle', '🕯️', 'Vela', 'home'],
  ['book', '📕', 'Libro', 'office'],
  ['pencil', '✏️', 'Lápiz', 'office'],
  ['scroll', '📜', 'Pergamino', 'office'],
  ['paperclip', '📎', 'Clip', 'office'],
  ['envelope', '✉️', 'Sobre', 'office'],
  ['phone', '📱', 'Teléfono', 'tech'],
  ['laptop', '💻', 'Portátil', 'tech'],
  ['camera', '📷', 'Cámara', 'tech'],
  ['headphones', '🎧', 'Auriculares', 'tech'],
  ['tv', '📺', 'Televisor', 'tech'],
  ['battery', '🔋', 'Batería', 'tech'],
  ['guitar', '🎸', 'Guitarra', 'music'],
  ['violin', '🎻', 'Violín', 'music'],
  ['trumpet', '🎺', 'Trompeta', 'music'],
  ['drum', '🥁', 'Tambor', 'music'],
  ['ball', '⚽', 'Balón', 'sport'],
  ['tennis', '🎾', 'Pelota de tenis', 'sport'],
  ['dice', '🎲', 'Dado', 'sport'],
  ['kite', '🪁', 'Cometa', 'sport'],
  ['hat', '🎩', 'Sombrero', 'clothes'],
  ['glasses', '👓', 'Gafas', 'clothes'],
  ['shoe', '👟', 'Zapatilla', 'clothes'],
  ['glove', '🧤', 'Guante', 'clothes'],
  ['bag', '👜', 'Bolso', 'clothes'],
  ['crown', '👑', 'Corona', 'clothes'],
  ['cup', '☕', 'Taza', 'kitchen'],
  ['teapot', '🫖', 'Tetera', 'kitchen'],
  ['knife', '🔪', 'Cuchillo', 'kitchen'],
  ['pan', '🍳', 'Sartén', 'kitchen'],
]);

const FRUITS = build('fruits', [
  ['apple', '🍎', 'Manzana', 'tree'],
  ['greenapple', '🍏', 'Manzana verde', 'tree'],
  ['pear', '🍐', 'Pera', 'tree'],
  ['peach', '🍑', 'Melocotón', 'tree'],
  ['cherries', '🍒', 'Cerezas', 'tree'],
  ['orange', '🍊', 'Mandarina', 'citrus'],
  ['lemon', '🍋', 'Limón', 'citrus'],
  ['banana', '🍌', 'Plátano', 'tropical'],
  ['pineapple', '🍍', 'Piña', 'tropical'],
  ['mango', '🥭', 'Mango', 'tropical'],
  ['coconut', '🥥', 'Coco', 'tropical'],
  ['kiwi', '🥝', 'Kiwi', 'tropical'],
  ['grapes', '🍇', 'Uvas', 'vine'],
  ['melon', '🍈', 'Melón', 'vine'],
  ['watermelon', '🍉', 'Sandía', 'vine'],
  ['strawberry', '🍓', 'Fresa', 'berry'],
  ['blueberries', '🫐', 'Arándanos', 'berry'],
  ['avocado', '🥑', 'Aguacate', 'veg'],
  ['tomato', '🍅', 'Tomate', 'veg'],
  ['carrot', '🥕', 'Zanahoria', 'veg'],
  ['corn', '🌽', 'Maíz', 'veg'],
  ['pepper', '🫑', 'Pimiento', 'veg'],
  ['eggplant', '🍆', 'Berenjena', 'veg'],
  ['broccoli', '🥦', 'Brócoli', 'veg'],
]);

const VEHICLES = build('vehicles', [
  ['car', '🚗', 'Coche', 'road'],
  ['taxi', '🚕', 'Taxi', 'road'],
  ['bus', '🚌', 'Autobús', 'road'],
  ['truck', '🚚', 'Camión', 'road'],
  ['tractor', '🚜', 'Tractor', 'road'],
  ['racecar', '🏎️', 'Coche de carreras', 'road'],
  ['police', '🚓', 'Coche patrulla', 'road'],
  ['ambulance', '🚑', 'Ambulancia', 'road'],
  ['firetruck', '🚒', 'Camión de bomberos', 'road'],
  ['motorcycle', '🏍️', 'Moto', 'two'],
  ['bicycle', '🚲', 'Bicicleta', 'two'],
  ['scooter', '🛴', 'Patinete', 'two'],
  ['train', '🚆', 'Tren', 'rail'],
  ['tram', '🚊', 'Tranvía', 'rail'],
  ['metro', '🚇', 'Metro', 'rail'],
  ['airplane', '✈️', 'Avión', 'air'],
  ['helicopter', '🚁', 'Helicóptero', 'air'],
  ['rocket', '🚀', 'Cohete', 'air'],
  ['balloon', '🎈', 'Globo', 'air'],
  ['ship', '🚢', 'Barco', 'water'],
  ['sailboat', '⛵', 'Velero', 'water'],
  ['canoe', '🛶', 'Canoa', 'water'],
  ['speedboat', '🚤', 'Lancha', 'water'],
]);

const PLACES = build('places', [
  ['house', '🏠', 'Casa', 'building'],
  ['office', '🏢', 'Oficina', 'building'],
  ['hospital', '🏥', 'Hospital', 'building'],
  ['school', '🏫', 'Escuela', 'building'],
  ['bank', '🏦', 'Banco', 'building'],
  ['factory', '🏭', 'Fábrica', 'building'],
  ['castle', '🏰', 'Castillo', 'monument'],
  ['church', '⛪', 'Iglesia', 'monument'],
  ['stadium', '🏟️', 'Estadio', 'monument'],
  ['temple', '🏛️', 'Templo', 'monument'],
  ['tent', '⛺', 'Campamento', 'outdoor'],
  ['mountain', '⛰️', 'Montaña', 'outdoor'],
  ['volcano', '🌋', 'Volcán', 'outdoor'],
  ['beach', '🏖️', 'Playa', 'outdoor'],
  ['island', '🏝️', 'Isla', 'outdoor'],
  ['desert', '🏜️', 'Desierto', 'outdoor'],
  ['park', '🏞️', 'Parque', 'outdoor'],
  ['bridge', '🌉', 'Puente', 'city'],
  ['city', '🏙️', 'Ciudad', 'city'],
  ['fountain', '⛲', 'Fuente', 'city'],
  ['ferris', '🎡', 'Noria', 'city'],
  ['station', '🚉', 'Estación', 'city'],
]);

const SHAPE_KINDS: readonly ShapeKind[] = [
  'circle',
  'square',
  'triangle',
  'diamond',
  'star',
  'hexagon',
  'cross',
  'ring',
];
const SHAPE_LABELS: Record<ShapeKind, string> = {
  circle: 'Círculo',
  square: 'Cuadrado',
  triangle: 'Triángulo',
  diamond: 'Rombo',
  star: 'Estrella',
  hexagon: 'Hexágono',
  cross: 'Cruz',
  ring: 'Anillo',
};
const SHAPE_COLOR_IDS = ['red', 'blue', 'green', 'amber', 'violet', 'teal'];

const SHAPES: PictogramDef[] = SHAPE_KINDS.flatMap((kind) =>
  SHAPE_COLOR_IDS.map((colorId) => ({
    id: `shapes.${kind}-${colorId}`,
    label: `${SHAPE_LABELS[kind]} ${getColor(colorId).name.toLowerCase()}`,
    group: 'shapes' as const,
    family: kind,
    shape: { kind, colorId },
  })),
);

export const PICTOGRAMS: readonly PictogramDef[] = [
  ...ANIMALS,
  ...OBJECTS,
  ...FRUITS,
  ...VEHICLES,
  ...PLACES,
  ...SHAPES,
];

export const PICTOGRAM_GROUP_LABELS: Record<PictogramGroup, string> = {
  animals: 'Animales',
  objects: 'Objetos',
  fruits: 'Frutas y verduras',
  vehicles: 'Vehículos',
  places: 'Lugares',
  shapes: 'Figuras geométricas',
};

const byId = new Map(PICTOGRAMS.map((p) => [p.id, p]));

export function getPictogram(id: string): PictogramDef {
  const p = byId.get(id);
  if (!p) throw new Error(`Pictograma desconocido: ${id}`);
  return p;
}

export function pictogramStimulus(p: PictogramDef): Stimulus & { kind: 'image' } {
  return { kind: 'image', key: `i:${p.id}`, pictogramId: p.id };
}

export function pictogramsIn(groups: readonly PictogramGroup[]): PictogramDef[] {
  const set = new Set(groups.length ? groups : (['animals'] as PictogramGroup[]));
  return PICTOGRAMS.filter((p) => set.has(p.group));
}

/**
 * Elige `count` pictogramas distintos. Con `similarity` alta se concentran en
 * pocas familias (más fácil confundirlos); con baja, se reparten.
 */
export function pickPictograms(
  rng: Rng,
  pool: readonly PictogramDef[],
  count: number,
  similarity: number,
): PictogramDef[] {
  if (count > pool.length) throw new RangeError(`Solo hay ${pool.length} pictogramas para ${count}`);
  if (similarity < 0.4) return rng.sample(pool, count);
  const families = rng.shuffle([...new Set(pool.map((p) => p.family))]);
  const chosen: PictogramDef[] = [];
  for (const fam of families) {
    const members = rng.shuffle(pool.filter((p) => p.family === fam));
    for (const m of members) {
      if (chosen.length >= count) break;
      chosen.push(m);
    }
    if (chosen.length >= count) break;
  }
  return rng.shuffle(chosen);
}

/** Distractores: con similitud alta, de las mismas familias que los objetivos. */
export function pickPictogramDistractors(
  rng: Rng,
  pool: readonly PictogramDef[],
  targets: readonly PictogramDef[],
  count: number,
  similarity: number,
): PictogramDef[] {
  const targetIds = new Set(targets.map((t) => t.id));
  const targetFamilies = new Set(targets.map((t) => t.family));
  const candidates = pool.filter((p) => !targetIds.has(p.id));
  const near = rng.shuffle(candidates.filter((p) => targetFamilies.has(p.family)));
  const far = rng.shuffle(candidates.filter((p) => !targetFamilies.has(p.family)));
  const result: PictogramDef[] = [];
  while (result.length < count && (near.length || far.length)) {
    const takeNear = near.length > 0 && (far.length === 0 || rng.chance(similarity));
    result.push((takeNear ? near : far).shift()!);
  }
  return result;
}

