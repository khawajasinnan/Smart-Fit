// Re-render Zayn's still pictures and the Home eyes' still from their three.js pages, after a
// change to assets/mascot/zayn.html or eyes.html (e.g. the 21 Nov 2026 "Ink & Rose" recolour).
//
//   cd frontend
//   node tool/mascot/render_stills.mjs        (needs e2e/node_modules: npm.cmd install there once)
//
// Each picture is rendered at 2x (headless browsers lay out small windows wrongly) and shrunk:
// assets/mascot/still/<mood>.png 280x280, assets/mascot/zayn_avatar.png 256x256 (a winking
// portrait), assets/mascot/still/eyes.png 300x144.
import { createRequire } from 'node:module';
import { mkdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { execFileSync } from 'node:child_process';

const here = dirname(fileURLToPath(import.meta.url));
const frontend = resolve(here, '..', '..');
const mascot = join(frontend, 'assets', 'mascot');
const require = createRequire(join(frontend, '..', 'e2e', 'package.json'));
const { chromium } = require('playwright');

const MOODS = ['idle', 'hello', 'happy', 'excited', 'sassy', 'confused', 'sad', 'thinking', 'listening', 'love',
  'surprised', 'proud', 'wink', 'eyeroll', 'shrug', 'clap', 'dance', 'hairflip', 'cool', 'vogue', 'snap', 'strut',
  'kiss', 'selfie', 'spin', 'facepalm', 'thumbsup', 'nod', 'headshake', 'bow', 'point', 'laugh', 'yawn', 'measure'];

const raw = join(here, '.raw');
mkdirSync(raw, { recursive: true });
const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--allow-file-access-from-files'] });
const page = await browser.newPage();

async function shot(file, query, w, h, out) {
  await page.setViewportSize({ width: w, height: h });
  await page.goto(`${pathToFileURL(join(mascot, file)).href}?${query}`);
  // both pages swap the WebGL canvas for an <img> of the frame when it is ready
  await page.waitForSelector('body > img', { state: 'attached', timeout: 30_000 });
  await page.waitForFunction(() => document.querySelector('body > img')?.complete);
  await page.screenshot({ path: join(raw, out), omitBackground: true });
}

const jobs = [];
for (const mood of MOODS) {
  await shot('zayn.html', `mood=${mood}&still=1`, 560, 560, `${mood}.png`);
  jobs.push([`${mood}.png`, join(mascot, 'still', `${mood}.png`), 280, 280]);
}
await shot('zayn.html', 'mood=wink&still=1&portrait=1', 512, 512, 'avatar.png');
jobs.push(['avatar.png', join(mascot, 'zayn_avatar.png'), 256, 256]);
await shot('eyes.html', 'still=1&react=happy', 600, 288, 'eyes.png');
jobs.push(['eyes.png', join(mascot, 'still', 'eyes.png'), 300, 144]);
await browser.close();

const python = resolve(frontend, '..', 'backend', '.venv-cpu', 'Scripts', 'python.exe');
const script = `
import sys, json
from PIL import Image
for src, dst, w, h in json.loads(sys.argv[2]):
    Image.open(sys.argv[1] + '/' + src).convert('RGBA').resize((w, h), Image.LANCZOS).save(dst, optimize=True)
print('wrote', len(json.loads(sys.argv[2])), 'pictures')
`;
execFileSync(python, ['-c', script, raw, JSON.stringify(jobs)], { stdio: 'inherit' });
