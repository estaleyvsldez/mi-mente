/* global __dirname */
/**
 * Compila la versión web de NeuroMemory para publicarla como artefacto (página alojada
 * en una ruta que no se conoce de antemano, p. ej. /_f/v1/).
 *
 *   node scripts/build-artifact.js   →  dist-artifact/
 *
 * 1. Exporta la web con una base ficticia (/__NMBASE__) en lugar de la raíz.
 * 2. Sustituye esa base por la ruta real, calculada en el navegador al cargar la página,
 *    en el HTML (rutas relativas) y en el JavaScript (rutas de recursos, fragmentos y la
 *    base del enrutador).
 * La base de datos web usa sql.js + IndexedDB (src/data/database.web.ts), que no necesita
 * aislamiento entre orígenes.
 */
const { execSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const OUT = path.join(ROOT, 'dist-artifact');
const APP_JSON = path.join(ROOT, 'app.json');
const PLACEHOLDER = '/__NMBASE__';

const original = fs.readFileSync(APP_JSON, 'utf8');
const config = JSON.parse(original);
config.expo.experiments = { ...(config.expo.experiments ?? {}), baseUrl: PLACEHOLDER };
fs.writeFileSync(APP_JSON, JSON.stringify(config, null, 2));
try {
  fs.rmSync(OUT, { recursive: true, force: true });
  execSync(`npx expo export --platform web --output-dir ${JSON.stringify(OUT)}`, {
    cwd: ROOT,
    stdio: 'inherit',
    env: { ...process.env, EXPO_OFFLINE: '1', CI: '1' },
  });
} finally {
  fs.writeFileSync(APP_JSON, original);
}

const BASE_EXPR = '(globalThis.__NM_BASE||"")';
let replaced = 0;
function walk(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const file = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(file);
    else if (entry.name.endsWith('.js')) {
      let code = fs.readFileSync(file, 'utf8');
      if (!code.includes(PLACEHOLDER)) continue;
      // Dentro de cadenas JSON escapadas (manifiesto de la app): base vacía.
      code = code.split(`\\"${PLACEHOLDER}\\"`).join('\\"\\"');
      // Literales "/__NMBASE__..." → expresión con la base real.
      const parts = code.split(`"${PLACEHOLDER}`);
      replaced += parts.length - 1;
      code = parts.join(`${BASE_EXPR}+"`);
      if (code.includes(PLACEHOLDER)) throw new Error(`Quedan apariciones de la base sin sustituir en ${file}`);
      fs.writeFileSync(file, code);
    }
  }
}
walk(OUT);

// El visor reserva los nombres que empiezan por «_» (Expo usa _expo/ y fragmentos _layout-…):
// se renombran, junto con los corchetes de rutas dinámicas, y se actualizan las referencias.
const renames = [];
(function collect(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const file = path.join(dir, entry.name);
    if (entry.isDirectory()) collect(file);
    else {
      const rel = path.relative(OUT, file).split(path.sep).join('/');
      const safe = rel
        .split('/')
        .map((seg) => seg.replace(/^_+/, (m) => 'u'.repeat(m.length)).replace(/[[\]]/g, ''))
        .join('/');
      if (safe !== rel) renames.push([rel, safe]);
    }
  }
})(OUT);
for (const [from, to] of renames) {
  fs.mkdirSync(path.dirname(path.join(OUT, to)), { recursive: true });
  fs.renameSync(path.join(OUT, from), path.join(OUT, to));
}
(function rewrite(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const file = path.join(dir, entry.name);
    if (entry.isDirectory()) rewrite(file);
    else if (/\.(js|html)$/.test(entry.name)) {
      let text = fs.readFileSync(file, 'utf8');
      const before = text;
      for (const [from, to] of renames) text = text.split(`/${from}"`).join(`/${to}"`);
      if (text !== before) fs.writeFileSync(file, text);
    }
  }
})(OUT);
fs.rmSync(path.join(OUT, '_expo'), { recursive: true, force: true });

// HTML: rutas relativas y cálculo de la base antes de cargar ningún script.
const htmlFile = path.join(OUT, 'index.html');
let html = fs.readFileSync(htmlFile, 'utf8');
html = html.split(`"${PLACEHOLDER}/`).join('"./');
if (html.includes(PLACEHOLDER)) throw new Error('Quedan apariciones de la base en index.html');
// La dirección de la página no cambia al navegar (se conserva la del artefacto): así, al
// recargar, el servidor encuentra siempre index.html y la app vuelve al inicio.
const baseScript = `<script>(function(){var k='nm-base',p=location.pathname,b=null;try{b=sessionStorage.getItem(k)}catch(e){}if(b===null||p.indexOf(b+'/')!==0){b=p.replace(/\\/[^\\/]*$/,'')}try{sessionStorage.setItem(k,b)}catch(e){}globalThis.__NM_BASE=b;var u=location.href;['pushState','replaceState'].forEach(function(m){var o=history[m].bind(history);history[m]=function(s,t){return o(s,t,u)}})})()</script>`;
html = html.replace('<head>', `<head>${baseScript}`);
// Aviso de carga hasta que React monte la app (SQLite en WebAssembly tarda unos segundos).
html = html.replace(
  '<div id="root"></div>',
  '<div id="root"><div style="height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;font:500 15px system-ui,sans-serif;color:#8a8f98;background:#0B0D12"><svg width="56" height="56" viewBox="0 0 48 48"><path d="M14 33V15l20 18V15" stroke="#ECEAE4" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/><circle cx="14" cy="15" r="4" fill="#FFB547"/><circle cx="34" cy="33" r="4" fill="#FFB547"/></svg>Cargando NeuroMemory…</div></div>',
);
html = html.replace(
  /<title>[^<]*<\/title>/,
  '<title>NeuroMemory</title><meta name="claude:search" content="NeuroMemory, aplicación de entrenamiento de memoria: números, colores, imágenes, palabras, textos y memoria espacial, con velocidad de exposición configurable, niveles adaptativos, estadísticas e historial. Interfaz móvil oscura o clara con acento ámbar.">',
);
// viewport-fit=cover: la app de iPhone de Claude informa de los márgenes seguros (barra superior,
// indicador de inicio) y la app ya los respeta con react-native-safe-area-context.
const viewport = 'width=device-width, initial-scale=1, shrink-to-fit=no';
if (!html.includes(viewport)) throw new Error('No se encontró la etiqueta viewport de Expo');
html = html.replace(viewport, `${viewport}, viewport-fit=cover`);
// Copia en la nube del progreso (capacidad db del artefacto): se carga antes que la app, que la
// usa desde src/data/database.web.ts si está disponible.
fs.copyFileSync(path.join(ROOT, 'web', 'nm-cloud.js'), path.join(OUT, 'nm-cloud.js'));
const firstScript = html.indexOf('<script src="./');
if (firstScript < 0) throw new Error('No se encontraron los scripts de la app en index.html');
html = `${html.slice(0, firstScript)}<script src="./nm-cloud.js" defer></script>${html.slice(firstScript)}`;
fs.writeFileSync(htmlFile, html);
console.log(`dist-artifact listo: ${replaced} rutas convertidas, ${renames.length} archivos renombrados.`);
