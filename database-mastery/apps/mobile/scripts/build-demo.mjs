// Builds the browser demo of DATABASE MASTERY into dist-demo/: the Expo web export in demo mode (EXPO_PUBLIC_DEMO=1),
// real PostgreSQL via PGlite (WebAssembly, loaded from jsDelivr by public/demo/engine.js) and an index.html that works as a standalone page under any path.
// Usage: node scripts/build-demo.mjs
import { execSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const out = path.join(root, 'dist-demo');
fs.rmSync(out, { recursive: true, force: true });
execSync(`npx expo export --platform web --output-dir ${JSON.stringify(out)}`, { cwd: root, stdio: 'inherit', env: { ...process.env, EXPO_PUBLIC_DEMO: '1', CI: '1' } });

const indexPath = path.join(out, 'index.html');
let html = fs.readFileSync(indexPath, 'utf8');
// Hosts may reserve names that start with "_": serve the bundle from ./static instead of /_expo/static.
fs.renameSync(path.join(out, '_expo/static'), path.join(out, 'static'));
fs.rmSync(path.join(out, '_expo'), { recursive: true, force: true });
html = html.replace(/(src|href)="\/_expo\/static/g, '$1="./static').replace(/<link rel="icon"[^>]*>/, '');
// Expo Router routes on location.pathname. The page may be served under any path, so: remember where its files live,
// load the engine module from there, then present the app at "/" (only the in-page URL changes; nothing is reloaded).
const boot = `<script>(function(){var b=new URL('./',location.href).href;window.DM_DEMO_BASE=b;
import(b+'demo/engine.js').then(function(m){window.DM_ENGINE_MOD=m}).catch(function(){});
try{history.replaceState(null,'','/')}catch(e){}})();</script>`;
html = html.replace('</body>', `${boot}</body>`);
html = html.replace('<title>', '<meta name="claude:search" content="DATABASE MASTERY es un juego educativo para aprender bases de datos desde cero con una instructora animada, NOVA. Se juega con lecciones interactivas, misiones de empresas ficticias y un laboratorio con PostgreSQL real dentro del navegador. Estética futurista azul y cian, pensada para iPhone.">\n<title>');
html = html.replace(/<title>[^<]*<\/title>/, '<title>DATABASE MASTERY</title>');
fs.writeFileSync(indexPath, html);
for (const f of ['metadata.json', 'favicon.ico', 'assets']) fs.rmSync(path.join(out, f), { recursive: true, force: true });
console.log('demo ready in', out);
