// node scripts/capture.mjs [--thumbs] [--hero <framesDir>] [--names blob,otter,robot] [--size 320] [--fps 20]
// Needs a built gallery (pnpm run build). Uses system Chrome (CHROME_PATH overrides) with SwiftShader WebGL.
import { mkdirSync, readFileSync, rmSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';
import { preview } from 'vite';

const argv = process.argv.slice(2);
const flag = (f) => argv.includes(f);
const opt = (f, d) => { const i = argv.indexOf(f); return i >= 0 ? argv[i + 1] : d; };
const root = fileURLToPath(new URL('..', import.meta.url));
const index = JSON.parse(readFileSync(new URL('../../../templates/index.json', import.meta.url), 'utf8'));

// Port 4173 is only a preference: if it is taken, vite picks the next free one and we read it back.
const server = await preview({ root, preview: { port: 4173 } });
const base = server.resolvedUrls.local[0]; // e.g. http://localhost:4173/
let browser;
// SwiftShader noise, not ours: driver perf notes on readback and a missing optional extension.
const BENIGN = /GL Driver Message|KHR_parallel_shader_compile/;

async function open(names, size, width, extra = '') {
  const page = await browser.newPage({ viewport: { width, height: size }, deviceScaleFactor: 1 });
  const problems = [];
  page.on('pageerror', (e) => problems.push(e.message));
  page.on('console', (m) => { if ((m.type() === 'warning' || m.type() === 'error') && !BENIGN.test(m.text())) problems.push(m.text()); });
  await page.goto(`${base}stage.html?names=${names.join(',')}&size=${size}${extra}`);
  await page.evaluate(() => window.stage.ready);
  return { page, problems };
}

try {
  // Launched inside try so the preview server is closed even if Chrome fails to start.
  browser = await chromium.launch({
    ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : { channel: 'chrome' }),
    args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
  });
  if (flag('--thumbs')) {
    const out = fileURLToPath(new URL('../public/thumbs/', import.meta.url));
    mkdirSync(out, { recursive: true });
    for (const { name } of index.templates) {
      const { page, problems } = await open([name], 256, 256, '&bg=none');
      await page.evaluate(() => window.stage.step(1 / 30, 45)); // 1.5 s: entrance settled, idle pose
      await page.screenshot({ path: `${out}${name}.png`, omitBackground: true });
      if (problems.length) throw new Error(`${name}: ${problems.join(' | ')}`);
      await page.close();
      console.log(`thumb ${name}`);
    }
  }
  const heroDir = opt('--hero');
  if (heroDir) {
    const names = opt('--names', 'blob,otter,robot').split(',');
    const size = Number(opt('--size', '320'));
    const fps = Number(opt('--fps', '20'));
    rmSync(heroDir, { recursive: true, force: true });
    mkdirSync(heroDir, { recursive: true });
    const { page, problems } = await open(names, size, size * names.length);
    const loop = await page.evaluate(() => window.stage.loopSeconds);
    await page.evaluate(([dt, n]) => window.stage.step(dt, n), [1 / fps, fps * loop]); // warm-up loop: the capture starts where it ends
    const frames = fps * loop;
    for (let i = 0; i < frames; i++) {
      await page.evaluate((dt) => window.stage.step(dt), 1 / fps);
      await page.screenshot({ path: `${heroDir}/frame-${String(i).padStart(4, '0')}.png` });
    }
    if (problems.length) throw new Error(problems.join(' | '));
    console.log(`hero: ${frames} frames in ${heroDir}`);
  }
} finally {
  await browser?.close();
  server.httpServer.close();
}
