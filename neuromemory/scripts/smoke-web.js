/* global __dirname */
/**
 * Prueba de humo de la interfaz en Chromium sobre la exportación web.
 *
 *   npm run export:web && npm run smoke:web [-- tipo1 tipo2 ...]
 *
 * Para cada tipo de ejercicio (todos por defecto): abre la configuración, inicia una
 * sesión libre, deja pasar la presentación, envía la respuesta y comprueba que aparece
 * el resultado de la ronda sin errores en consola. Guarda capturas en dist-web-smoke/.
 * La app objetivo es iOS; esto verifica la lógica de pantallas y navegación.
 */
const fs = require('fs');
const http = require('http');
const path = require('path');
const { chromium } = require('playwright');

const ROOT = path.join(__dirname, '..', 'dist-web');
const OUT = path.join(__dirname, '..', 'dist-web-smoke');
const PORT = 8091;
const TYPES = [...fs.readFileSync(path.join(__dirname, '..', 'src', 'domain', 'catalog.ts'), 'utf8').matchAll(/^\s*'([a-z]+-[a-z-]+)': t\(/gm)].map((m) => m[1]);
const MIME = { '.html': 'text/html', '.js': 'application/javascript', '.wasm': 'application/wasm', '.png': 'image/png', '.ttf': 'font/ttf', '.json': 'application/json', '.wav': 'audio/wav' };

function serve() {
  return http
    .createServer((req, res) => {
      let file = path.join(ROOT, decodeURIComponent(req.url.split('?')[0]));
      if (!file.startsWith(ROOT) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) file = path.join(ROOT, 'index.html');
      // expo-sqlite en web necesita SharedArrayBuffer (aislamiento entre orígenes).
      res.setHeader('Cross-Origin-Embedder-Policy', 'require-corp');
      res.setHeader('Cross-Origin-Opener-Policy', 'same-origin');
      res.setHeader('Content-Type', MIME[path.extname(file)] || 'application/octet-stream');
      fs.createReadStream(file).pipe(res);
    })
    .listen(PORT);
}

(async () => {
  if (!fs.existsSync(ROOT)) throw new Error('Falta dist-web: ejecuta antes «npm run export:web».');
  fs.mkdirSync(OUT, { recursive: true });
  const types = process.argv.slice(2).length ? process.argv.slice(2) : TYPES;
  const server = serve();
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ viewport: { width: 390, height: 844 } })).newPage();
  const errors = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  const button = (name) => page.getByRole('button', { name, exact: true }).last();
  const text = () => page.evaluate(() => document.body.innerText);
  const base = `http://localhost:${PORT}`;

  await page.goto(base, { waitUntil: 'networkidle' });
  await page.waitForTimeout(1000);
  await button('Continuar').click();
  await button('Continuar').click();
  await button('Empezar').click();
  await page.waitForTimeout(600);

  let failures = 0;
  for (const type of types) {
    const before = errors.length;
    let result = 'ok';
    try {
      await page.goto(`${base}/configure?mode=free&type=${type}`, { waitUntil: 'networkidle' });
      await button('Empezar').click();
      await button('Comenzar').click();
      const start = Date.now();
      let phase = '';
      while (Date.now() - start < 60000 && !phase) {
        const t = await text();
        if (t.includes('Comprobar')) phase = 'recall';
        else if (t.includes('Sí, la vi')) phase = 'probes';
        else if (t.includes('Siguiente ronda')) phase = 'feedback';
        else await page.waitForTimeout(150);
      }
      if (!phase) throw new Error('no llegó a la fase de recuerdo');
      await page.screenshot({ path: path.join(OUT, `${type}-recall.png`) });
      if (phase === 'recall') await button('Comprobar').click();
      while (phase === 'probes' && (await page.getByRole('button', { name: 'No la vi' }).count())) {
        await page.getByRole('button', { name: 'No la vi' }).first().click();
        await page.waitForTimeout(200);
      }
      await page.getByText('precisión', { exact: true }).first().waitFor({ timeout: 8000 });
      await page.screenshot({ path: path.join(OUT, `${type}-result.png`) });
    } catch (e) {
      result = `FALLO: ${e.message.split('\n')[0]}`;
    }
    const newErrors = errors.slice(before);
    if (result !== 'ok' || newErrors.length) failures++;
    console.log(`${type.padEnd(16)} ${result}${newErrors.length ? `  errores de consola: ${newErrors.join(' | ')}` : ''}`);
  }
  await browser.close();
  server.close();
  console.log(failures ? `\n${failures} tipo(s) con problemas.` : `\n${types.length} tipos correctos.`);
  process.exit(failures ? 1 : 0);
})().catch((e) => {
  console.error(e.message);
  process.exit(1);
});
