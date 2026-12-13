import type { Rng } from '../core/rng';

/** Banco de frases originales de longitud variada (palabras: 5–18). */
export const PHRASES: readonly string[] = [
  'El tren de las ocho salió con retraso.',
  'Mi vecina riega las plantas cada mañana.',
  'La biblioteca cierra los domingos por la tarde.',
  'Un gato gris dormía sobre el tejado caliente.',
  'Compramos pan, queso y tomates en el mercado.',
  'El faro iluminaba el puerto durante la tormenta.',
  'Los niños construyeron una cabaña junto al río.',
  'La reunión empezará en cuanto llegue la directora.',
  'Guardé las llaves en el cajón de la cocina.',
  'El pintor mezcló azul y amarillo para obtener verde.',
  'Cada invierno las grullas cruzan el valle hacia el sur.',
  'El cartero dejó un paquete pequeño en la puerta azul.',
  'La orquesta ensayó la sinfonía tres veces antes del estreno.',
  'Subimos a la colina para ver el amanecer sobre el mar.',
  'Mi abuelo arreglaba relojes antiguos en un taller estrecho.',
  'El jardín botánico tiene más de mil especies de plantas.',
  'Olvidé el paraguas en el autobús y empezó a llover.',
  'La panadería de la esquina abre a las seis en punto.',
  'Un viejo mapa indicaba una cueva detrás de la cascada.',
  'Los científicos midieron la temperatura del lago durante un año.',
  'El equipo celebró la victoria con una cena en la plaza.',
  'Leí la carta dos veces antes de entender el mensaje.',
  'La niebla cubrió el puente y los coches avanzaron despacio.',
  'El museo expone un barco vikingo encontrado en el fondo del fiordo.',
  'Mi hermana aprendió a tocar el violín con solo diez años.',
  'Las luces de la ciudad se encendieron cuando cayó la noche.',
  'El cocinero añadió una pizca de sal y removió la sopa lentamente.',
  'Durante el viaje contamos veintitrés molinos de viento junto a la carretera.',
  'La profesora pidió que escribiéramos un poema sobre el otoño.',
  'Encontramos una moneda antigua enterrada bajo las raíces del roble.',
  'El astronauta observó la Tierra desde la ventana de la estación espacial.',
  'Un perro blanco acompañó a los excursionistas hasta el refugio de montaña.',
  'El mercado de los sábados vende flores, miel y cerámica artesanal.',
  'La tormenta derribó tres árboles y dejó sin luz a todo el barrio.',
  'Pedro anotó en su cuaderno el nombre de cada estrella que reconocía.',
  'El barco pesquero regresó al puerto cargado de sardinas y boquerones.',
  'La exposición de fotografía estará abierta hasta el último día de marzo.',
  'Antes de dormir, la abuela contaba historias de piratas y tesoros perdidos.',
  'El ingeniero diseñó un puente capaz de resistir terremotos y vientos muy fuertes.',
  'En la estación, una banda de música tocaba para los viajeros que esperaban el tren.',
];

const NAMES = ['Lucía', 'Marcos', 'Elena', 'Javier', 'Irene', 'Tomás', 'Carmen', 'Diego', 'Nuria', 'Pablo', 'Sara', 'Andrés'];
const DAYS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'];
const CITIES = ['Valencia', 'Sevilla', 'Bilbao', 'Granada', 'Oviedo', 'Zaragoza', 'Málaga', 'Salamanca', 'Toledo', 'Cádiz'];
const TRANSPORTS = ['tren', 'autobús', 'coche', 'avión', 'barco', 'bicicleta'];
const RELATIVES = ['su hermano', 'su abuela', 'una amiga', 'su prima', 'un compañero', 'su tío'];
const COLORS = ['verde', 'azul', 'roja', 'amarilla', 'negra', 'blanca'];
const HOURS = ['las siete', 'las nueve', 'las diez y media', 'las doce', 'las tres', 'las cinco y cuarto'];
const WEATHER = ['llovía', 'hacía mucho viento', 'hacía sol', 'había niebla', 'nevaba'];
const PLACES = ['museo', 'mercado', 'puerto', 'castillo', 'jardín botánico', 'teatro'];
const OBJECTS = ['libros', 'postales', 'naranjas', 'cuadernos', 'entradas', 'camisetas'];
const FOODS = ['paella', 'sopa de pescado', 'tortilla', 'ensalada', 'arroz con verduras', 'gazpacho'];
const ANIMALS = ['un perro', 'un gato', 'dos patos', 'un caballo', 'una cabra', 'un loro'];
const NUMBERS = ['dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve', 'diez', 'doce'];

export interface ParagraphFact {
  slot: string;
  value: string;
  question: string;
  /** Valores alternativos plausibles para usar como distractores. */
  alternatives: readonly string[];
  /** ¿Es una palabra clave apta para el ejercicio de palabras clave? */
  keyword: boolean;
}

export interface Paragraph {
  text: string;
  facts: ParagraphFact[];
}

interface SentenceTemplate {
  build(v: Record<string, string>): string;
  slots: Array<{ slot: string; pool: readonly string[]; question: (v: Record<string, string>) => string; keyword: boolean }>;
}

const TEMPLATES: SentenceTemplate[] = [
  {
    build: (v) => `El ${v.day}, ${v.name} viajó en ${v.transport} a ${v.city} para visitar a ${v.relative}.`,
    slots: [
      { slot: 'day', pool: DAYS, question: (v) => `¿Qué día viajó ${v.name}?`, keyword: false },
      { slot: 'transport', pool: TRANSPORTS, question: (v) => `¿En qué medio de transporte viajó ${v.name}?`, keyword: true },
      { slot: 'city', pool: CITIES, question: (v) => `¿A qué ciudad fue ${v.name}?`, keyword: true },
      { slot: 'relative', pool: RELATIVES, question: (v) => `¿A quién fue a visitar ${v.name}?`, keyword: false },
    ],
  },
  {
    build: (v) => `Llevaba una maleta ${v.color} y salió de casa a ${v.hour}.`,
    slots: [
      { slot: 'color', pool: COLORS, question: () => '¿De qué color era la maleta?', keyword: false },
      { slot: 'hour', pool: HOURS, question: () => '¿A qué hora salió de casa?', keyword: false },
    ],
  },
  {
    build: (v) => `Al llegar ${v.weather}, así que fue directamente al ${v.place}.`,
    slots: [
      { slot: 'weather', pool: WEATHER, question: () => '¿Qué tiempo hacía al llegar?', keyword: false },
      { slot: 'place', pool: PLACES, question: () => '¿Adónde fue primero?', keyword: true },
    ],
  },
  {
    build: (v) => `Allí compró ${v.number} ${v.object} para regalar.`,
    slots: [
      { slot: 'number', pool: NUMBERS, question: (v) => `¿Cuántos ${v.object} compró?`, keyword: false },
      { slot: 'object', pool: OBJECTS, question: () => '¿Qué compró para regalar?', keyword: true },
    ],
  },
  {
    build: (v) => `Para comer pidió ${v.food} en un restaurante junto a la plaza.`,
    slots: [{ slot: 'food', pool: FOODS, question: () => '¿Qué pidió para comer?', keyword: true }],
  },
  {
    build: (v) => `Por la tarde vio ${v.animal} jugando cerca de la fuente.`,
    slots: [{ slot: 'animal', pool: ANIMALS, question: () => '¿Qué animal vio por la tarde?', keyword: false }],
  },
];

/**
 * Genera un párrafo con `factCount` datos memorizables (aprox.).
 * Las frases se añaden en orden narrativo hasta alcanzar los datos pedidos.
 */
export function generateParagraph(rng: Rng, factCount: number): Paragraph {
  const values: Record<string, string> = {
    name: rng.pick(NAMES),
    day: rng.pick(DAYS),
    transport: rng.pick(TRANSPORTS),
    city: rng.pick(CITIES),
    relative: rng.pick(RELATIVES),
    color: rng.pick(COLORS),
    hour: rng.pick(HOURS),
    weather: rng.pick(WEATHER),
    place: rng.pick(PLACES),
    number: rng.pick(NUMBERS),
    object: rng.pick(OBJECTS),
    food: rng.pick(FOODS),
    animal: rng.pick(ANIMALS),
  };
  const sentences: string[] = [];
  const facts: ParagraphFact[] = [];
  for (const t of TEMPLATES) {
    if (facts.length >= factCount && sentences.length >= 2) break;
    sentences.push(t.build(values));
    for (const s of t.slots) {
      facts.push({
        slot: s.slot,
        value: values[s.slot],
        question: s.question(values),
        alternatives: s.pool.filter((p) => p !== values[s.slot]),
        keyword: s.keyword,
      });
    }
  }
  return { text: sentences.join(' '), facts };
}

/** Separa una frase en palabras (sin puntuación) manteniendo el orden. */
export function tokenizePhrase(phrase: string): string[] {
  return phrase
    .replace(/[.,;:¿?¡!]/g, ' ')
    .split(/\s+/)
    .filter(Boolean);
}

/** Frase con un número de palabras cercano a `wordCount`. */
export function pickPhrase(rng: Rng, wordCount: number, pool: readonly string[] = PHRASES): string {
  const scored = pool.map((p) => ({ p, d: Math.abs(tokenizePhrase(p).length - wordCount) + rng.next() * 1.5 }));
  scored.sort((a, b) => a.d - b.d);
  return scored[0].p;
}
