// Render the SmartFit mark (a white hanger on a violet tile, 25 Nov 2026; was a rose kurta) into
// every icon the app ships, then let flutter_launcher_icons make the Android/iOS launcher sets.
//
//   cd frontend
//   node tool/brand/render_brand.mjs          (needs e2e/node_modules: npm.cmd install there once)
//   dart run flutter_launcher_icons
//
// The artwork is drawn here (SVG) so it can be changed in one place; brand.py does the resizing.
import { createRequire } from 'node:module';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';

const here = dirname(fileURLToPath(import.meta.url));
const frontend = resolve(here, '..', '..');
const require = createRequire(join(frontend, '..', 'e2e', 'package.json'));
const { chromium } = require('playwright');

export const INK = '#5B21B6'; // deep violet (25 Nov 2026: the lavender redesign)
const VIOLET = '#8B5CF6';
const GOLD = '#F5B82E';

// The hanger of the user's UI images (25 Nov 2026), centred on (256, 256) in a 512 box, with a sparkle.
const hanger = (stroke = '#FFFFFF', sparkle = GOLD) => `
  <g fill="none" stroke="${stroke}" stroke-width="30" stroke-linecap="round" stroke-linejoin="round">
    <path d="M220 150 q0-46 38-46 q38 0 38 38 q0 30-40 42 v30"/>
    <path d="M256 214 L112 330 q-18 16 8 16 h272 q26 0 8-16 Z"/>
  </g>
  <path d="M392 96 q6 26 30 30 q-24 4-30 30 q-6-26-30-30 q24-4 30-30z" fill="${sparkle}"/>`;

const svg = (body, { tile = true, rx = 116, scale = 1 } = {}) => `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
  <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${VIOLET}"/><stop offset="1" stop-color="${INK}"/></linearGradient></defs>
  ${tile ? `<rect width="512" height="512" rx="${rx}" fill="url(#g)"/>` : ''}
  <g transform="translate(256 256) scale(${scale}) translate(-256 -256)">${body}</g>
</svg>`;

// name -> [svg, size]
const ART = {
  mark: [svg(hanger()), 1024], // in-app logo (rounded tile)
  app_icon: [svg(hanger(), { rx: 0 }), 1024], // launcher (full square; the OS rounds it)
  app_icon_foreground: [svg(hanger(), { tile: false, scale: 0.7 }), 1024], // adaptive icon foreground (safe zone)
  maskable: [svg(hanger(), { rx: 0, scale: 0.76 }), 512], // web maskable
  launch_logo: [svg(hanger()), 384], // Android splash
  mono: [svg(hanger('#FFFFFF', '#00000000'), { tile: false }), 512], // notification silhouette reference
};

const out = join(here, '.out');
mkdirSync(out, { recursive: true });
writeFileSync(join(here, 'smartfit_mark.svg'), svg(hanger()).trim() + '\n');
const browser = await chromium.launch();
const page = await browser.newPage();
for (const [name, [art, size]] of Object.entries(ART)) {
  await page.setViewportSize({ width: size, height: size });
  await page.setContent(`<html><body style="margin:0;background:transparent">${art.replace('width="512" height="512"', `width="${size}" height="${size}"`)}</body></html>`);
  await page.screenshot({ path: join(out, `${name}.png`), omitBackground: true, clip: { x: 0, y: 0, width: size, height: size } });
}
await browser.close();
const python = resolve(frontend, '..', 'backend', '.venv-cpu', 'Scripts', 'python.exe');
execFileSync(python, [join(here, 'brand.py'), out, frontend], { stdio: 'inherit' });
