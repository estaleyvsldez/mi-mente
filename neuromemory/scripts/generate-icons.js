/* global __dirname */
/**
 * Genera los iconos de la app (icono iOS, splash, favicon y capas Android) a partir
 * del logotipo de NeuroMemory, renderizando SVG con el Chromium de Playwright.
 * Uso: node scripts/generate-icons.js
 */
const path = require('path');
const { chromium } = require('playwright');

const BG = '#0B0D12';
const INK = '#ECEAE4';
const ACCENT = '#FFB547';

const mark = (ink, accent) => `
  <path d="M14 33V15l20 18V15" stroke="${ink}" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="14" cy="15" r="4" fill="${accent}"/>
  <circle cx="34" cy="33" r="4" fill="${accent}"/>
  <circle cx="14" cy="33" r="2.6" fill="${ink}"/>
  <circle cx="34" cy="15" r="2.6" fill="${ink}"/>
  <rect x="22.5" y="22.5" width="3" height="3" rx="1.5" fill="${accent}"/>`;

const svg = ({ size, bg, scale, ink = INK, accent = ACCENT, ring = true, glow = true }) => `
<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 48 48">
  <defs>
    <radialGradient id="g" cx="50%" cy="38%" r="70%">
      <stop offset="0" stop-color="#1B2130"/><stop offset="1" stop-color="${bg ?? BG}"/>
    </radialGradient>
  </defs>
  ${bg === null ? '' : `<rect width="48" height="48" fill="${glow ? 'url(#g)' : bg}"/>`}
  <g transform="translate(24 24) scale(${scale}) translate(-24 -24)">
    ${ring ? `<circle cx="24" cy="24" r="21" stroke="${ink}" stroke-opacity="0.16" stroke-width="1.6" fill="none"/>` : ''}
    ${mark(ink, accent)}
  </g>
</svg>`;

const outputs = [
  { file: 'icon.png', size: 1024, opts: { bg: BG, scale: 0.62 } },
  { file: 'splash-icon.png', size: 512, opts: { bg: null, scale: 0.9, ring: false, ink: '#16181D', accent: '#B86E00' } },
  { file: 'splash-icon-dark.png', size: 512, opts: { bg: null, scale: 0.9, ring: false } },
  { file: 'favicon.png', size: 64, opts: { bg: BG, scale: 0.8, ring: false, glow: false } },
  { file: 'android-icon-foreground.png', size: 512, opts: { bg: null, scale: 0.5 } },
  { file: 'android-icon-background.png', size: 512, opts: { bg: BG, scale: 0, ring: false } },
  { file: 'android-icon-monochrome.png', size: 512, opts: { bg: null, scale: 0.5, ink: '#000000', accent: '#000000' } },
];

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  for (const o of outputs) {
    await page.setViewportSize({ width: o.size, height: o.size });
    await page.setContent(`<html><body style="margin:0;background:transparent">${svg({ size: o.size, ...o.opts })}</body></html>`);
    await page.locator('svg').screenshot({ path: path.join(__dirname, '..', 'assets', o.file), omitBackground: true });
    console.log('assets/' + o.file);
  }
  await browser.close();
})();
