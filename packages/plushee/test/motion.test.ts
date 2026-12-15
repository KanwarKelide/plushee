import { describe, expect, test } from 'vitest';
import { type MotionFrame, type MotionInput, createMotion } from '../src/motion/motion';

const base: MotionInput = { dt: 1 / 60, state: 'idle', gazeTarget: null, hovered: false, reducedMotion: false };

function run(seconds: number, input: Partial<MotionInput> = {}, m = createMotion({ random: () => 0.99 })) {
  const frames: MotionFrame[] = [];
  for (let i = 0; i < Math.round(seconds * 60); i++) frames.push(m.step({ ...base, ...input }));
  return { frames, m };
}

describe('motion core', () => {
  test('idle breathes around 1 and stays grounded', () => {
    const { frames } = run(5);
    for (const f of frames.slice(60)) {
      expect(f.squash).toBeGreaterThan(0.96);
      expect(f.squash).toBeLessThan(1.04);
      expect(f.hop).toBe(0);
    }
  });
  test('success hops and bursts once per jump', () => {
    const { frames } = run(1, { state: 'success' });
    expect(Math.max(...frames.map((f) => f.hop))).toBeGreaterThan(0.3);
    expect(frames.filter((f) => f.burst).length).toBe(1);
    expect(frames.at(-1)!.happy).toBe(true);
  });
  test('reduced motion never hops or shakes', () => {
    const s = run(3, { state: 'success', reducedMotion: true });
    expect(Math.max(...s.frames.map((f) => f.hop))).toBe(0);
    const e = run(1, { state: 'error', reducedMotion: true });
    expect(Math.max(...e.frames.map((f) => Math.abs(f.roll)))).toBe(0);
  });
  test('error drains colour, frowns, and the shake decays', () => {
    const { frames } = run(2, { state: 'error' });
    const last = frames.at(-1)!;
    expect(last.error).toBeGreaterThan(0.9);
    expect(last.mouth).toBe('frown');
    expect(Math.abs(frames[90]!.roll)).toBeLessThan(0.01);
    expect(Math.max(...frames.slice(0, 20).map((f) => Math.abs(f.roll)))).toBeGreaterThan(0.03);
  });
  test('loading shows o-mouth, dots, and looks around', () => {
    const { frames } = run(3, { state: 'loading' });
    expect(frames.at(-1)!.mouth).toBe('o');
    expect(frames[60]!.dots).toBeGreaterThan(0.9);
    const yaws = frames.map((f) => f.yaw);
    expect(Math.max(...yaws)).toBeGreaterThan(0.2);
    expect(Math.min(...yaws)).toBeLessThan(-0.2);
  });
  test('gaze follows target and clamps', () => {
    const { frames } = run(2, { gazeTarget: { x: 5, y: 0 } });
    expect(frames.at(-1)!.yaw).toBeCloseTo(0.6, 1);
  });
  test('blinks when idle, never while happy', () => {
    const idle = run(6);
    expect(Math.min(...idle.frames.map((f) => f.eyeOpen))).toBeLessThan(0.2);
    const happy = run(6, { hovered: true });
    expect(Math.min(...happy.frames.map((f) => f.eyeOpen))).toBe(1);
  });
  test('success celebrates once, then holds a calm happy face', () => {
    const { frames } = run(6, { state: 'success' });
    expect(frames.filter((f) => f.burst).length).toBe(1);
    expect(Math.max(...frames.slice(180).map((f) => f.hop))).toBe(0);
    expect(frames.at(-1)!.happy).toBe(true);
  });
  test('re-entering success replays the celebration', () => {
    const m = createMotion({ random: () => 0.99 });
    const bursts = (state: MotionInput['state'], secs: number) => run(secs, { state }, m).frames.filter((f) => f.burst).length;
    expect(bursts('success', 2)).toBe(1);
    expect(bursts('idle', 1)).toBe(0);
    expect(bursts('success', 2)).toBe(1);
  });
  test('enter() pops in with a squash that springs back past 1', () => {
    const m = createMotion({ random: () => 0.99 });
    m.enter(false);
    const fr = run(1, {}, m).frames;
    expect(fr[0]!.squash).toBeLessThan(0.9);
    expect(Math.max(...fr.map((f) => f.squash))).toBeGreaterThan(1.02);
    expect(fr.at(-1)!.squash).toBeCloseTo(1, 1);
    const r = createMotion({ random: () => 0.99 });
    r.enter(true);
    expect(r.step(base).squash).toBeGreaterThan(0.99);
  });
  test('non-finite input never poisons the state', () => {
    const { frames } = run(1, { gazeTarget: { x: Number.NaN, y: Number.POSITIVE_INFINITY } });
    const m = createMotion({ random: () => 0.99 });
    m.step({ ...base, dt: Number.NaN });
    const after = m.step(base);
    for (const f of [...frames, after]) {
      for (const v of [f.squash, f.hop, f.yaw, f.pitch, f.roll, f.eyeOpen]) expect(Number.isFinite(v)).toBe(true);
    }
  });
  test('poke makes it happy briefly', () => {
    const m = createMotion({ random: () => 0.99 });
    m.poke();
    expect(m.step(base).happy).toBe(true);
    const later = run(1.5, {}, m).frames.at(-1)!;
    expect(later.happy).toBe(false);
  });
  test('spring and hop agree across frame rates (30 / 60 / 144 fps)', () => {
    const at = (fps: number) => {
      const go = (input: Partial<MotionInput>, poke: boolean) => {
        const m = createMotion({ random: () => 0.99 });
        if (poke) m.poke();
        let squashMin = Infinity, hopMax = 0;
        for (let k = 0; k < fps; k++) {
          const f = m.step({ ...base, dt: 1 / fps, ...input });
          squashMin = Math.min(squashMin, f.squash);
          hopMax = Math.max(hopMax, f.hop);
        }
        return { squashMin, hopMax };
      };
      return { poke: go({}, true).squashMin, hop: go({ state: 'success' }, false).hopMax };
    };
    const r = [30, 60, 144].map(at);
    for (const k of ['poke', 'hop'] as const) {
      const v = r.map((x) => x[k]);
      expect((Math.max(...v) - Math.min(...v)) / Math.max(...v)).toBeLessThan(0.02);
    }
  });
  test('reduced motion cancels an in-flight or pending hop', () => {
    const m = createMotion({ random: () => 0.99 });
    const early = run(0.05, { state: 'success' }, m); // jump scheduled, not yet launched
    expect(early.frames.some((f) => f.burst)).toBe(false);
    const a = run(1, { state: 'success', reducedMotion: true }, m).frames;
    expect(Math.max(...a.map((f) => f.hop))).toBe(0);
    expect(a.some((f) => f.burst)).toBe(false);
    const n = createMotion({ random: () => 0.99 });
    const mid = run(0.3, { state: 'success' }, n).frames;
    expect(Math.max(...mid.map((f) => f.hop))).toBeGreaterThan(0.05); // airborne now
    const b = run(1, { state: 'success', reducedMotion: true }, n).frames;
    expect(Math.max(...b.map((f) => f.hop))).toBe(0);
  });
});
