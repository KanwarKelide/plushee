// Capture page, not linked from the gallery. Drives MascotEngine frame by frame (no rAF loop), so a
// slow software renderer still produces an evenly timed animation. Query: ?names=a,b,c&size=320
import { MascotEngine, type MascotState } from 'plushee';

const q = new URLSearchParams(location.search);
const names = (q.get('names') ?? 'blob').split(',');
const size = Number(q.get('size') ?? 320);
// Thumbnails: transparent page so the PNG sits on any background.
if (q.get('bg') === 'none') {
  document.documentElement.style.background = 'transparent';
  document.body.style.background = 'transparent';
}

/** One loop of the hero: idle (cursor sweep) → loading → error → success → idle. Seconds. */
export const LOOP_SECONDS = 8;
const TIMELINE: Array<[number, MascotState]> = [[0, 'idle'], [1.6, 'loading'], [4, 'error'], [5.6, 'success'], [7.6, 'idle']];

function stateAt(s: number): MascotState {
  let cur: MascotState = 'idle';
  for (const [at, st] of TIMELINE) if (s >= at) cur = st;
  return cur;
}

/** mulberry32: seeded, so blinks land on the same frames on every capture. */
function seeded(seed: number) {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const row = document.getElementById('row')!;
const engines = names.map((n, i) => {
  const canvas = document.createElement('canvas');
  canvas.style.width = `${size}px`;
  canvas.style.height = `${size}px`;
  row.append(canvas);
  const e = new MascotEngine({ canvas, random: seeded(i + 1) });
  e.resize(size, size);
  return { e, src: `./mascots/${n}.glb` };
});

let t = 0;
async function ready() {
  const ok = await Promise.all(engines.map(({ e, src }) => e.load(src)));
  if (ok.some((x) => !x)) throw new Error(`a mascot failed to load: ${names.join(',')}`);
  await Promise.all(engines.map(({ e }) => e.precompile()));
  engines.forEach(({ e }) => e.enter());
}

declare global {
  interface Window { stage: { ready: Promise<void>; step(dt: number, frames?: number): void; loopSeconds: number } }
}

window.stage = {
  ready: ready(),
  loopSeconds: LOOP_SECONDS,
  step(dt, frames = 1) {
    for (let k = 0; k < frames; k++) {
      t += dt;
      const s = stateAt(t % LOOP_SECONDS);
      for (const { e } of engines) {
        e.setState(s);
        if (s === 'idle') e.setPointer(0.8 * Math.sin(t * 1.3), 0.25, true);
        else e.setPointer(0, 0, false);
        e.tick(dt);
      }
    }
  },
};
