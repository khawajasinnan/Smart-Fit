// Render the 3D garments in studio.html into the app's turntable frames.
//
//   cd frontend
//   node tool/garments/render.mjs                    # every item, 48 frames each, into assets/garments/
//   node tool/garments/render.mjs kurta tee_slim     # just these
//   node tool/garments/render.mjs --preview kurta    # 4 angles into tool/garments/preview/ (to look at)
//
// Uses the Playwright copy in e2e/node_modules (run `npm.cmd install` there once) and Pillow
// (backend/.venv-cpu) to turn the PNG frames into small WebP files.
import { createRequire } from 'node:module';
import { mkdirSync, writeFileSync, rmSync, existsSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { execFileSync } from 'node:child_process';

const here = dirname(fileURLToPath(import.meta.url));
const frontend = resolve(here, '..', '..');
const require = createRequire(join(frontend, '..', 'e2e', 'package.json'));
const { chromium } = require('playwright');

const args = process.argv.slice(2);
const preview = args.includes('--preview');
const names = args.filter((a) => !a.startsWith('--'));

// Every turntable the app uses: [name, builder, options, width, height]
const ITEMS = [
  ['kurta', 'kurta', {}, 720, 900],
  ['waistcoat', 'kurta_waistcoat', {}, 720, 900],
  ['kameez', 'kameez', {}, 720, 900],
  ['shirt', 'shirt', {}, 720, 760],
  ['jeans', 'jeans', {}, 560, 900],
  ['dressform', 'dressform', {}, 640, 900],
  ['hairhead', 'hairhead', {}, 720, 720],
  ['tee_slim', 'tee', { fit: 'slim' }, 640, 640, 'still'],
  ['tee_regular', 'tee', { fit: 'regular' }, 640, 640, 'still'],
  ['tee_oversized', 'tee', { fit: 'oversized' }, 640, 640, 'still'],
  ['jeans_slim', 'jeans', { fit: 'slim' }, 420, 900, 'still'],
  ['jeans_straight', 'jeans', { fit: 'straight' }, 420, 900, 'still'],
  ['jeans_wide', 'jeans', { fit: 'wide' }, 420, 900, 'still'],
  // the app's loader: a rose kurta with gold work, 24 frames (assets/loader/cloth_NN.png)
  ['loader', 'kurta', { shalwar: false, color: '#B83266', thread: '#E2C27A', button: '#E2C27A' }, 520, 640, 'loader'],
];

const FRAMES = 48;
const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--allow-file-access-from-files'] });
const page = await browser.newPage();
const python = resolve(frontend, '..', 'backend', '.venv-cpu', 'Scripts', 'python.exe');

for (const [name, builder, opts, w, h, kind] of ITEMS) {
  if (names.length && !names.includes(name)) continue;
  await page.setViewportSize({ width: w, height: h });
  await page.goto(`${pathToFileURL(join(here, 'studio.html')).href}?w=${w}&h=${h}`);
  await page.waitForFunction(() => typeof window.sfRender === 'function');
  const still = kind === 'still';
  const loader = kind === 'loader';
  const count = loader ? 24 : FRAMES;
  const angles = preview ? [0, 35, 90, 200] : still ? [-25] : Array.from({ length: count }, (_, i) => (i * 360) / count);
  const out = preview ? join(here, 'preview') : loader ? join(frontend, 'assets', 'loader') : join(frontend, 'assets', 'garments', still ? 'fits' : name);
  const raw = join(here, '.raw', name);
  rmSync(raw, { recursive: true, force: true });
  mkdirSync(raw, { recursive: true });
  mkdirSync(out, { recursive: true });
  const t0 = Date.now();
  for (let i = 0; i < angles.length; i++) {
    const url = await page.evaluate(([b, a, o]) => window.sfRender(b, a, o), [builder, angles[i], opts]);
    writeFileSync(join(raw, `${String(i).padStart(2, '0')}.png`), Buffer.from(url.split(',')[1], 'base64'));
  }
  // PNG -> WebP (preview: one contact sheet PNG instead)
  execFileSync(python, [join(here, 'pack.py'), raw, out, name, preview ? 'preview' : still ? 'still' : loader ? 'loader' : 'frames'], { stdio: 'inherit' });
  console.log(`${name}: ${angles.length} frames in ${((Date.now() - t0) / 1000).toFixed(1)} s -> ${out}`);
}
await browser.close();
if (!preview && ITEMS.some(([n, , , , , k]) => k === 'still' && (!names.length || names.includes(n)))) {
  execFileSync(python, [join(here, 'crop_fits.py'), join(frontend, 'assets', 'garments', 'fits')], { stdio: 'inherit' });
}
if (existsSync(join(here, '.raw'))) rmSync(join(here, '.raw'), { recursive: true, force: true });
