// Render a Three.js effect headlessly and write raw float frames (RGBA, linear,
// premultiplied). No web server and no window: files are served by intercepting
// requests inside the headless browser.
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, extname, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

const USAGE = `usage: node capture.mjs [options]
  --effect NAME   dissolve | shockwave | displacement | flow | glow (default dissolve)
  --out DIR       output folder (default out/<effect>)
  --frames N      default 36        --fps N       default 24
  --width N       default 640       --height N    default 360
  --seed N        default 7
  --probe         print the two alpha probes as JSON and exit
  --gpu           use the GPU instead of the CPU renderer (SwiftShader)
  --channel NAME  installed browser to drive (default chrome)`;

const { values } = parseArgs({
  options: {
    effect: { type: 'string', default: 'dissolve' }, out: { type: 'string' },
    frames: { type: 'string', default: '36' }, fps: { type: 'string', default: '24' },
    width: { type: 'string', default: '640' }, height: { type: 'string', default: '360' },
    seed: { type: 'string', default: '7' }, probe: { type: 'boolean', default: false },
    gpu: { type: 'boolean', default: false }, channel: { type: 'string', default: 'chrome' },
    help: { type: 'boolean', default: false },
  },
});
if (values.help) {
  console.log(USAGE);
  process.exit(0);
}
const frames = Number(values.frames);
if (![frames, +values.width, +values.height].every((n) => Number.isInteger(n) && n > 0)) {
  console.error('frames, width and height must be positive integers\n' + USAGE);
  process.exit(2);
}

let chromium;
try {
  ({ chromium } = await import('playwright-core'));
} catch {
  console.error('playwright-core is missing: run "npm install" in this folder first');
  process.exit(2);
}

const root = dirname(fileURLToPath(import.meta.url));
const TYPES = { '.html': 'text/html', '.mjs': 'text/javascript', '.js': 'text/javascript' };
const HTML = `<!DOCTYPE html><meta charset="utf-8"><title>vfx</title>
<script type="importmap">{"imports":{"three":"/node_modules/three/build/three.module.js"}}</script>
<body style="margin:0"><script type="module" src="/page.mjs"></script></body>`;

const browser = await chromium.launch({
  channel: values.channel,
  headless: true,
  args: values.gpu ? [] : ['--use-gl=angle', '--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'],
});
try {
  const page = await browser.newPage();
  const problems = [];
  page.on('pageerror', (error) => problems.push(error.message));
  page.on('console', (message) => { if (message.type() === 'error') problems.push(message.text()); });
  await page.route('http://vfx.test/**', async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/') return route.fulfill({ contentType: 'text/html', body: HTML });
    const file = resolve(join(root, decodeURIComponent(path)));
    if (!file.startsWith(root + sep)) return route.fulfill({ status: 403 });
    try {
      return await route.fulfill({ contentType: TYPES[extname(file)] ?? 'application/octet-stream', body: await readFile(file) });
    } catch {
      return route.fulfill({ status: 404 });
    }
  });
  const query = new URLSearchParams({
    effect: values.effect, width: values.width, height: values.height,
    frames: values.frames, fps: values.fps, seed: values.seed,
  });
  await page.goto(`http://vfx.test/?${query}`);
  try {
    await page.waitForFunction(() => window.ready === true, null, { timeout: 120000 });
  } catch {
    throw new Error(`page did not start: ${problems.join('; ') || 'timeout'}`);
  }
  const info = await page.evaluate(() => window.vfxInfo);
  if (values.probe) {
    console.log(JSON.stringify({ ...info, ...(await page.evaluate(() => window.alphaProbe())) }, null, 2));
  } else {
    const out = resolve(values.out ?? join('out', values.effect));
    await mkdir(out, { recursive: true });
    for (let i = 0; i < frames; i++) {
      const data = await page.evaluate((n) => window.renderFrame(n), i);
      await writeFile(join(out, `frame_${String(i).padStart(4, '0')}.f32`), Buffer.from(data, 'base64'));
    }
    console.log(`three r${info.three} on ${info.renderer}: ${frames} frames of ${values.width}x${values.height}`);
  }
  // Shader compile errors are logged, not thrown: fail on them.
  if (problems.length) throw new Error(problems.join('\n'));
} finally {
  await browser.close();
}
