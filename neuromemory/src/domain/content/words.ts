import type { Rng } from '../core/rng';
import type { Stimulus } from '../core/types';

/**
 * Banco léxico en español agrupado por campo semántico. Las listas
 * "relacionadas" se extraen de un mismo campo; las "sin relación", de campos distintos.
 */
export const WORD_FIELDS: Record<string, readonly string[]> = {
  animales: [
    'perro',
    'gato',
    'caballo',
    'tigre',
    'oveja',
    'águila',
    'delfín',
    'conejo',
    'lobo',
    'zorro',
    'ciervo',
    'tortuga',
    'ballena',
    'búho',
    'abeja',
    'jirafa',
  ],
  frutas: [
    'manzana',
    'pera',
    'naranja',
    'limón',
    'plátano',
    'cereza',
    'ciruela',
    'melón',
    'sandía',
    'uva',
    'fresa',
    'kiwi',
    'mango',
    'piña',
    'higo',
    'granada',
  ],
  cocina: [
    'cuchara',
    'tenedor',
    'cazo',
    'sartén',
    'horno',
    'plato',
    'vaso',
    'jarra',
    'colador',
    'olla',
    'mantel',
    'servilleta',
    'bandeja',
    'rallador',
    'cuchillo',
    'taza',
  ],
  ropa: [
    'camisa',
    'pantalón',
    'abrigo',
    'bufanda',
    'chaqueta',
    'falda',
    'calcetín',
    'guante',
    'sombrero',
    'cinturón',
    'corbata',
    'chaleco',
    'vestido',
    'gorra',
    'botas',
    'jersey',
  ],
  profesiones: [
    'médico',
    'abogado',
    'carpintero',
    'piloto',
    'cocinero',
    'maestro',
    'pintor',
    'bombero',
    'enfermera',
    'arquitecto',
    'panadero',
    'juez',
    'músico',
    'fontanero',
    'periodista',
    'jardinero',
  ],
  naturaleza: [
    'río',
    'montaña',
    'bosque',
    'lago',
    'valle',
    'colina',
    'playa',
    'desierto',
    'cascada',
    'pradera',
    'cueva',
    'volcán',
    'isla',
    'arena',
    'roca',
    'glaciar',
  ],
  ciudad: [
    'calle',
    'plaza',
    'puente',
    'semáforo',
    'parque',
    'museo',
    'mercado',
    'estación',
    'avenida',
    'farola',
    'tienda',
    'edificio',
    'catedral',
    'biblioteca',
    'teatro',
    'esquina',
  ],
  casa: [
    'ventana',
    'puerta',
    'tejado',
    'escalera',
    'sofá',
    'lámpara',
    'armario',
    'alfombra',
    'espejo',
    'cortina',
    'estante',
    'cajón',
    'balcón',
    'pasillo',
    'chimenea',
    'almohada',
  ],
  herramientas: [
    'martillo',
    'clavo',
    'tornillo',
    'sierra',
    'taladro',
    'pinzas',
    'lima',
    'cincel',
    'nivel',
    'regla',
    'brocha',
    'pala',
    'rastrillo',
    'hacha',
    'tenaza',
    'cuerda',
  ],
  música: [
    'guitarra',
    'piano',
    'violín',
    'tambor',
    'flauta',
    'trompeta',
    'arpa',
    'acordeón',
    'saxofón',
    'clarinete',
    'batería',
    'órgano',
    'partitura',
    'melodía',
    'ritmo',
    'coro',
  ],
  deportes: [
    'fútbol',
    'tenis',
    'natación',
    'ciclismo',
    'remo',
    'esgrima',
    'boxeo',
    'golf',
    'atletismo',
    'esquí',
    'voleibol',
    'judo',
    'escalada',
    'surf',
    'rugby',
    'patinaje',
  ],
  cuerpo: [
    'mano',
    'rodilla',
    'codo',
    'hombro',
    'tobillo',
    'frente',
    'mejilla',
    'cuello',
    'espalda',
    'muñeca',
    'pulmón',
    'corazón',
    'ceja',
    'barbilla',
    'dedo',
    'oreja',
  ],
  clima: [
    'lluvia',
    'nieve',
    'niebla',
    'granizo',
    'viento',
    'tormenta',
    'rayo',
    'trueno',
    'nube',
    'helada',
    'brisa',
    'sequía',
    'rocío',
    'huracán',
    'arcoíris',
    'escarcha',
  ],
  oficina: [
    'carpeta',
    'grapadora',
    'lápiz',
    'cuaderno',
    'sobre',
    'sello',
    'agenda',
    'archivo',
    'tijeras',
    'pegamento',
    'calendario',
    'informe',
    'impresora',
    'teclado',
    'pantalla',
    'clip',
  ],
  transporte: [
    'tren',
    'avión',
    'barco',
    'bicicleta',
    'autobús',
    'camión',
    'metro',
    'tranvía',
    'velero',
    'moto',
    'taxi',
    'cohete',
    'globo',
    'canoa',
    'furgoneta',
    'helicóptero',
  ],
  abstractos: [
    'libertad',
    'memoria',
    'justicia',
    'silencio',
    'promesa',
    'destino',
    'verdad',
    'idea',
    'paciencia',
    'orgullo',
    'deseo',
    'valor',
    'calma',
    'sorpresa',
    'esperanza',
    'olvido',
  ],
};

export const WORD_FIELD_LABELS: Record<string, string> = {
  animales: 'Animales',
  frutas: 'Frutas',
  cocina: 'Cocina',
  ropa: 'Ropa',
  profesiones: 'Profesiones',
  naturaleza: 'Naturaleza',
  ciudad: 'Ciudad',
  casa: 'Casa',
  herramientas: 'Herramientas',
  música: 'Música',
  deportes: 'Deportes',
  cuerpo: 'Cuerpo humano',
  clima: 'Clima',
  oficina: 'Oficina',
  transporte: 'Transporte',
  abstractos: 'Conceptos',
};

export const ALL_WORDS: readonly string[] = [...new Set(Object.values(WORD_FIELDS).flat())];

/** Normaliza para comparar respuestas escritas: minúsculas, sin tildes ni espacios. */
export function normalizeWord(word: string): string {
  return word
    .trim()
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9ñ]/g, '');
}

/** Distancia de edición (Levenshtein) para tolerar erratas leves al escribir. */
export function editDistance(a: string, b: string): number {
  const m = a.length;
  const n = b.length;
  if (m === 0) return n;
  if (n === 0) return m;
  let prev = Array.from({ length: n + 1 }, (_, j) => j);
  for (let i = 1; i <= m; i++) {
    const cur = [i];
    for (let j = 1; j <= n; j++) {
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
    prev = cur;
  }
  return prev[n];
}

/** ¿`given` es la palabra `expected` (con tolerancia a una errata en palabras largas)? */
export function wordsMatch(given: string, expected: string): boolean {
  const g = normalizeWord(given);
  const e = normalizeWord(expected);
  if (!g) return false;
  if (g === e) return true;
  return e.length >= 6 && editDistance(g, e) <= 1;
}

export function wordStimulus(text: string): Stimulus & { kind: 'word' } {
  return { kind: 'word', key: `w:${normalizeWord(text)}`, text };
}

export function fieldOf(word: string): string | null {
  for (const [field, words] of Object.entries(WORD_FIELDS)) {
    if (words.includes(word)) return field;
  }
  return null;
}

/**
 * Lista de palabras. `related`: de 1-2 campos semánticos. `unrelated`: cada palabra
 * de un campo distinto. `complexity` alta favorece palabras más largas.
 */
export function pickWords(rng: Rng, count: number, relation: 'related' | 'unrelated', complexity: number): string[] {
  const fields = rng.shuffle(Object.keys(WORD_FIELDS));
  const preferLong = (words: readonly string[]) =>
    complexity > 0.5
      ? rng
          .shuffle(words)
          .sort((a, b) => b.length - a.length)
          .slice(0, Math.max(6, Math.ceil(words.length * 0.6)))
      : words;
  const result: string[] = [];
  const used = new Set<string>();
  const push = (w: string) => {
    if (!used.has(w)) {
      used.add(w);
      result.push(w);
    }
  };
  if (relation === 'related') {
    for (const f of fields) {
      for (const w of rng.shuffle(preferLong(WORD_FIELDS[f]))) {
        if (result.length >= count) break;
        push(w);
      }
      if (result.length >= count) break;
    }
  } else {
    let round = 0;
    while (result.length < count && round < 20) {
      for (const f of fields) {
        if (result.length >= count) break;
        const candidates = preferLong(WORD_FIELDS[f]).filter((w) => !used.has(w));
        if (candidates.length) push(rng.pick(candidates));
      }
      round++;
    }
  }
  return rng.shuffle(result);
}

/** Distractores léxicos: similitud alta → mismos campos semánticos. */
export function pickWordDistractors(rng: Rng, targets: readonly string[], count: number, similarity: number): string[] {
  const targetSet = new Set(targets.map(normalizeWord));
  const fields = new Set(targets.map(fieldOf).filter((f): f is string => !!f));
  const candidates = ALL_WORDS.filter((w) => !targetSet.has(normalizeWord(w)));
  const near = rng.shuffle(candidates.filter((w) => fields.has(fieldOf(w) ?? '')));
  const far = rng.shuffle(candidates.filter((w) => !fields.has(fieldOf(w) ?? '')));
  const result: string[] = [];
  while (result.length < count && (near.length || far.length)) {
    const takeNear = near.length > 0 && (far.length === 0 || rng.chance(similarity));
    result.push((takeNear ? near : far).shift()!);
  }
  return result;
}
