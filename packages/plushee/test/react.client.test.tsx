// @vitest-environment jsdom
import { StrictMode, act } from 'react';
import { type Root, createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest';

const h = vi.hoisted(() => {
  const instances: Array<InstanceType<typeof FakeEngine>> = [];
  class FakeEngine {
    static fail = false;
    static hit = false;
    static tickThrows = false;
    static compiled: Promise<void> = Promise.resolve();
    calls: Array<[string, unknown[]]> = [];
    disposed = false;
    constructor() {
      if (FakeEngine.fail) throw new Error('WebGL not supported');
      instances.push(this);
    }
    private rec(name: string, args: unknown[]) { this.calls.push([name, args]); }
    setState(...a: unknown[]) { this.rec('setState', a); }
    setMaterial(...a: unknown[]) { this.rec('setMaterial', a); }
    setPalette(...a: unknown[]) { this.rec('setPalette', a); }
    setReducedMotion(...a: unknown[]) { this.rec('setReducedMotion', a); }
    setPointer(...a: unknown[]) { this.rec('setPointer', a); }
    load(...a: unknown[]) { this.rec('load', a); return Promise.resolve(true); }
    enter() { this.rec('enter', []); }
    cancelLoad() { this.rec('cancelLoad', []); }
    precompile() { this.rec('precompile', []); return FakeEngine.compiled; }
    resize(...a: unknown[]) { this.rec('resize', a); }
    tick(...a: unknown[]) { this.rec('tick', a); if (FakeEngine.tickThrows) throw new Error('boom'); }
    hitTest(...a: unknown[]) { this.rec('hitTest', a); return FakeEngine.hit; }
    poke() { this.rec('poke', []); }
    dispose() { this.disposed = true; }
    last(name: string) { return [...this.calls].reverse().find(([n]) => n === name)?.[1]; }
    count(name: string) { return this.calls.filter(([n]) => n === name).length; }
  }
  return { FakeEngine, instances };
});

vi.mock('../src/render/engine', () => ({ MascotEngine: h.FakeEngine }));

import { Mascot } from '../src/react/mascot';

let frames: FrameRequestCallback[] = [];
let root: Root | null = null;
let host: HTMLDivElement;

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  h.instances.length = 0;
  h.FakeEngine.fail = false;
  h.FakeEngine.hit = false;
  h.FakeEngine.tickThrows = false;
  h.FakeEngine.compiled = Promise.resolve();
  frames = [];
  vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => { frames.push(cb); return frames.length; });
  vi.stubGlobal('cancelAnimationFrame', () => {});
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
  vi.stubGlobal('IntersectionObserver', class { observe() {} disconnect() {} });
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});

afterEach(() => {
  if (root) act(() => root!.unmount());
  root = null;
  host.remove();
  vi.unstubAllGlobals();
});

const settle = () => act(async () => { await vi.dynamicImportSettled(); });
const runFrame = () => { const f = frames; frames = []; for (const cb of f) cb(performance.now() + 16); };

describe('<Mascot> in the browser', () => {
  test('props changed before the engine exists are applied when it is created', async () => {
    act(() => root!.render(<Mascot name="otter" state="idle" />));
    act(() => root!.render(<Mascot name="otter" state="loading" material="vinyl" />));
    await settle();
    const e = h.instances[0]!;
    expect(e.last('setState')).toEqual(['loading']);
    expect(e.last('setMaterial')).toEqual(['vinyl']);
    expect(e.last('load')).toEqual(['/mascots/otter.glb']);
  });

  test('lookAt="none" set after mount stops cursor tracking', async () => {
    act(() => root!.render(<Mascot lookAt="cursor" />));
    await settle();
    act(() => root!.render(<Mascot lookAt="none" />));
    const e = h.instances[0]!;
    expect(e.last('setPointer')).toEqual([0, 0, false]);
    const before = e.count('setPointer');
    window.dispatchEvent(new MouseEvent('pointermove', { clientX: 5, clientY: 5 }));
    expect(e.count('setPointer')).toBe(before);
  });

  test('a hidden tab renders nothing; a visible one ticks', async () => {
    act(() => root!.render(<Mascot />));
    await settle();
    const e = h.instances[0]!;
    runFrame();
    expect(e.count('tick')).toBe(1);
    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
    runFrame();
    expect(e.count('tick')).toBe(1);
    delete (document as unknown as Record<string, unknown>).visibilityState;
  });

  test('unmount disposes the engine', async () => {
    act(() => root!.render(<Mascot />));
    await settle();
    act(() => root!.unmount());
    root = null;
    expect(h.instances[0]!.disposed).toBe(true);
  });

  test('StrictMode double-mount leaves exactly one live engine', async () => {
    act(() => root!.render(<StrictMode><Mascot /></StrictMode>));
    await settle();
    expect(h.instances.filter((i) => !i.disposed)).toHaveLength(1);
  });

  test('no WebGL: one warning, nothing thrown into the app', async () => {
    h.FakeEngine.fail = true;
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    act(() => root!.render(<Mascot />));
    await settle();
    expect(warn).toHaveBeenCalledTimes(1);
    expect(String(warn.mock.calls[0]![0])).toContain('PLUSHEE_WEBGL_UNAVAILABLE');
    warn.mockRestore();
  });

  test('without WebGL the fallback renders in place of the canvas', async () => {
    h.FakeEngine.fail = true;
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    act(() => root!.render(<Mascot fallback={<img alt="" src="/otter.png" />} />));
    await settle();
    expect(host.querySelector('canvas')).toBeNull();
    expect(host.querySelector('img')?.getAttribute('src')).toBe('/otter.png');
    warn.mockRestore();
  });

  test('canvas stays hidden until the requested mascot is mounted, then pops in', async () => {
    act(() => root!.render(<Mascot name="otter" />));
    const canvas = host.querySelector('canvas')!;
    expect(canvas.style.opacity).toBe('0');
    await settle();
    await act(async () => {});
    expect(canvas.style.opacity).toBe('1');
    expect(h.instances[0]!.count('enter')).toBe(1);
  });

  describe('poke on pointerdown (touch has no prior pointermove)', () => {
    const tap = (canvas: HTMLCanvasElement) => {
      canvas.getBoundingClientRect = () => ({ left: 0, top: 0, width: 200, height: 200, right: 200, bottom: 200, x: 0, y: 0, toJSON() {} });
      canvas.dispatchEvent(new MouseEvent('pointerdown', { clientX: 100, clientY: 50, bubbles: true }));
    };

    test.each(['cursor', 'none'] as const)('a tap on the mascot pokes it (lookAt=%s)', async (lookAt) => {
      h.FakeEngine.hit = true;
      act(() => root!.render(<Mascot lookAt={lookAt} />));
      await settle();
      const e = h.instances[0]!;
      const pointersBefore = e.count('setPointer');
      tap(host.querySelector('canvas')!);
      expect(e.last('hitTest')).toEqual([0, 0.5]); // NDC from the pointerdown event itself
      expect(e.count('poke')).toBe(1);
      if (lookAt === 'none') expect(e.count('setPointer')).toBe(pointersBefore); // no gaze from the tap
    });

    test('a tap that misses does not poke', async () => {
      act(() => root!.render(<Mascot />));
      await settle();
      tap(host.querySelector('canvas')!);
      expect(h.instances[0]!.count('poke')).toBe(0);
    });
  });

  describe('failure paths never stick or spam', () => {
    test('a throwing onReady is reported as such; the mascot still shows and ticks', async () => {
      const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
      act(() => root!.render(<Mascot name="otter" onReady={() => { throw new Error('host bug'); }} />));
      await settle();
      await act(async () => {});
      expect(warn).toHaveBeenCalledTimes(1);
      expect(String(warn.mock.calls[0]![0])).toContain('onReady');
      expect(String(warn.mock.calls[0]![0])).not.toContain('PLUSHEE_LOAD_FAILED');
      expect(host.querySelector('canvas')!.style.opacity).toBe('1');
      runFrame();
      expect(h.instances[0]!.count('tick')).toBe(1);
      warn.mockRestore();
    });

    test('a setup failure warns once and still reveals the canvas', async () => {
      const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
      vi.stubGlobal('matchMedia', undefined);
      act(() => root!.render(<Mascot name="otter" />));
      await settle();
      await act(async () => {});
      expect(warn).toHaveBeenCalledTimes(1);
      expect(String(warn.mock.calls[0]![0])).not.toContain('PLUSHEE_LOAD_FAILED');
      expect(host.querySelector('canvas')!.style.opacity).toBe('1');
      runFrame();
      expect(h.instances[0]!.count('tick')).toBe(1);
      warn.mockRestore();
    });

    test('old Safari matchMedia (addListener only) is supported', async () => {
      const added: unknown[] = [];
      const removed: unknown[] = [];
      vi.stubGlobal('matchMedia', () => ({ matches: true, addListener: (f: unknown) => added.push(f), removeListener: (f: unknown) => removed.push(f) }));
      act(() => root!.render(<Mascot />));
      await settle();
      expect(added).toHaveLength(1);
      expect(h.instances[0]!.last('setReducedMotion')).toEqual([true]);
      act(() => root!.unmount());
      root = null;
      expect(removed).toEqual(added);
    });

    test('a throwing tick warns once and stops the loop', async () => {
      const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
      h.FakeEngine.tickThrows = true;
      act(() => root!.render(<Mascot />));
      await settle();
      expect(() => runFrame()).not.toThrow();
      expect(frames).toHaveLength(0); // not rescheduled
      expect(warn).toHaveBeenCalledTimes(1);
      expect(h.instances[0]!.count('tick')).toBe(1);
      warn.mockRestore();
    });
  });

  test('removing src keeps the current mascot and cancels a pending load', async () => {
    act(() => root!.render(<Mascot name="otter" />));
    await settle();
    const e = h.instances[0]!;
    const loads = e.count('load');
    act(() => root!.render(<Mascot />));
    expect(e.count('cancelLoad')).toBe(1);
    expect(e.count('load')).toBe(loads);
  });

  test('the reveal waits for the shader precompile', async () => {
    let done!: () => void;
    h.FakeEngine.compiled = new Promise((res) => { done = res; });
    act(() => root!.render(<Mascot name="otter" />));
    const canvas = host.querySelector('canvas')!;
    await settle();
    await act(async () => {});
    expect(h.instances[0]!.count('precompile')).toBe(1);
    expect(canvas.style.opacity).toBe('0');
    await act(async () => { done(); });
    expect(canvas.style.opacity).toBe('1');
    expect(h.instances[0]!.count('enter')).toBe(1);
  });

  test('the pointer leaving the window resets the gaze; moving between elements does not', async () => {
    act(() => root!.render(<Mascot />));
    await settle();
    const e = h.instances[0]!;
    const html = document.documentElement;
    html.dispatchEvent(new MouseEvent('pointerout', { bubbles: true, relatedTarget: document.body }));
    expect(e.count('setPointer')).toBe(0);
    html.dispatchEvent(new MouseEvent('pointerout', { bubbles: true, relatedTarget: null }));
    expect(e.last('setPointer')).toEqual([0, 0, false]);
  });
});
