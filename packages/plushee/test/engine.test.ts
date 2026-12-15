import * as THREE from 'three';
import { describe, expect, test, vi } from 'vitest';
import { MascotEngine, type RendererLike } from '../src/render/engine';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { createPresetMaterials } from '../src/render/presets';
import { GOOD_EXTRAS, buildFixtureGlb, patchGlbJson } from './fixtures';

/** Sphere with every attribute the contract requires (position, normal, uv, _region). */
function contractGeometry() {
  const g = new THREE.SphereGeometry(1, 8, 6);
  g.setAttribute('_region', new THREE.BufferAttribute(new Float32Array(g.attributes.position!.count), 1));
  return g;
}

function sceneWith(name: string, offsetY = 0) {
  const scene = new THREE.Group();
  const body = new THREE.Mesh(contractGeometry());
  body.name = 'body';
  body.position.y = offsetY;
  body.userData = { plushee: { ...GOOD_EXTRAS, name } };
  scene.add(body);
  return scene;
}

function fakeRenderer(): RendererLike & { calls: Record<string, number> } {
  const calls: Record<string, number> = { render: 0, dispose: 0, forceContextLoss: 0 };
  return {
    calls,
    setSize() {}, setPixelRatio() {},
    render() { calls.render!++; },
    dispose() { calls.dispose!++; },
    forceContextLoss() { calls.forceContextLoss!++; },
  };
}
const canvas = {} as HTMLCanvasElement;

describe('MascotEngine', () => {
  test('shows placeholder and warns once when load fails', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const r = fakeRenderer();
    const e = new MascotEngine({ canvas, createRenderer: () => r, loadGltf: () => Promise.reject(new Error('404')) });
    await e.load('/mascots/nope.glb');
    expect(e.mascotName).toBe('placeholder');
    expect(warn).toHaveBeenCalledTimes(1);
    expect(String(warn.mock.calls[0]![0])).toContain('PLUSHEE_LOAD_FAILED');
    warn.mockRestore();
  });

  test('contract mismatch falls back without throwing', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const scene = new THREE.Group();
    const body = new THREE.Mesh(new THREE.SphereGeometry(1));
    body.name = 'body';
    body.userData = { plushee: { contract: 7 } };
    scene.add(body);
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer, loadGltf: async () => ({ scene }) });
    await expect(e.load('/x.glb')).resolves.toBe(true);
    expect(String(warn.mock.calls[0]![0])).toContain('PLUSHEE_CONTRACT_MISMATCH');
    warn.mockRestore();
  });

  test('tick renders and applies state', () => {
    const r = fakeRenderer();
    const e = new MascotEngine({ canvas, createRenderer: () => r });
    e.setState('loading');
    for (let i = 0; i < 60; i++) e.tick(1 / 60);
    expect(r.calls.render).toBe(60);
    expect(e.stats.frames).toBe(60);
    expect(e.debugFrame?.mouth).toBe('o');
  });

  test('loads a valid body and bakes its node transform', async () => {
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer, loadGltf: async () => ({ scene: sceneWith('lifted', 3) }) });
    await e.load('/x.glb');
    expect(e.mascotName).toBe('lifted');
    const g = e.debugBody!.geometry;
    g.computeBoundingBox();
    expect(g.boundingBox!.min.y).toBeCloseTo(2, 5);
  });

  test('a body that is not a single mesh falls back', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const scene = new THREE.Group();
    const body = new THREE.Group();
    body.name = 'body';
    scene.add(body);
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer, loadGltf: async () => ({ scene }) });
    await e.load('/x.glb');
    expect(e.mascotName).toBe('placeholder');
    expect(String(warn.mock.calls[0]![0])).toContain('PLUSHEE_CONTRACT_MISMATCH');
    warn.mockRestore();
  });

  test('a stale load that finishes late is discarded', async () => {
    let resolveA!: (v: { scene: THREE.Object3D }) => void;
    const loads: Record<string, Promise<{ scene: THREE.Object3D }>> = {
      a: new Promise((res) => { resolveA = res; }),
      b: Promise.resolve({ scene: sceneWith('bee') }),
    };
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer, loadGltf: (s) => loads[s]! });
    const pa = e.load('a');
    await e.load('b');
    resolveA({ scene: sceneWith('ant') });
    expect(await pa).toBe(false);
    expect(e.mascotName).toBe('bee');
  });

  test('pointer before any resize keeps the pose finite', () => {
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer });
    e.resize(0, 0);
    e.setPointer(0.5, 0.5, true);
    for (let i = 0; i < 30; i++) e.tick(1 / 60);
    expect(Number.isFinite(e.debugFrame!.yaw)).toBe(true);
    expect(Number.isFinite(e.debugFrame!.pitch)).toBe(true);
  });

  test('hover raycast runs only after the pointer moves', () => {
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer });
    e.resize(200, 200);
    const spy = vi.spyOn(e, 'hitTest');
    e.setPointer(0, 0, true);
    for (let i = 0; i < 10; i++) e.tick(1 / 60);
    expect(spy).toHaveBeenCalledTimes(1);
  });

  test('success hop shrinks the shadow and throws palette-b sparks', () => {
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer, random: () => 0.5 });
    e.setState('success');
    let minShadow = 1;
    let sparksSeen = 0;
    for (let i = 0; i < 40; i++) {
      e.tick(1 / 60);
      minShadow = Math.min(minShadow, e.debugShadow.scale.x);
      sparksSeen = Math.max(sparksSeen, e.debugSparks.filter((s) => s.visible).length);
    }
    expect(minShadow).toBeLessThan(0.9);
    expect(sparksSeen).toBe(10);
    expect(e.debugSparks[0]!.material).toBe(e.debugMaterials[1]);
  });

  test('dark palette switches the face to cream ink', () => {
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer });
    e.setPalette({ a: '#1b2340', b: '#e8ecf5' });
    expect(e.debugFace!.ink.color.getHexString()).toBe('fff4e6');
    e.setPalette(null);
    expect(e.debugFace!.ink.color.getHexString()).toBe('2b1e1a');
  });

  test('error droop leaves the eye anchor orientation alone', () => {
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer });
    const eye = e.debugFace!.eyes[0];
    const before = eye.group.quaternion.clone();
    e.setState('error');
    for (let i = 0; i < 60; i++) e.tick(1 / 60);
    expect(eye.group.quaternion.equals(before)).toBe(true);
    expect(eye.pivot.rotation.z).not.toBe(0);
  });

  test('dispose releases the context', () => {
    const r = fakeRenderer();
    const e = new MascotEngine({ canvas, createRenderer: () => r });
    e.dispose();
    expect(r.calls.dispose).toBe(1);
    expect(r.calls.forceContextLoss).toBe(1);
    expect(() => e.tick(0.016)).not.toThrow();
  });

  test('material and palette switches rebuild materials', () => {
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer });
    e.setMaterial('vinyl');
    e.setPalette({ a: '#7fd3ad', b: '#fbf4df' });
    expect(e.debugMaterials[0]!.clearcoat).toBe(1);
    expect(e.debugMaterials[0]!.color.getHexString()).toBe('7fd3ad');
  });
});

describe('MascotEngine contract parity with the validator', () => {
  // The warning uses the glTF attribute name, same wording as the validator.
  test.each([['normal', 'NORMAL'], ['uv', 'TEXCOORD_0'], ['_region', '_REGION']])('a body without %s falls back naming %s', async (attr, gltfName) => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const scene = sceneWith('holey');
    (scene.getObjectByName('body') as THREE.Mesh).geometry.deleteAttribute(attr);
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer, loadGltf: async () => ({ scene }) });
    await expect(e.load('/x.glb')).resolves.toBe(true);
    expect(e.mascotName).toBe('placeholder');
    expect(warn).toHaveBeenCalledTimes(1);
    expect(String(warn.mock.calls[0]![0])).toContain('PLUSHEE_CONTRACT_MISMATCH');
    expect(String(warn.mock.calls[0]![0])).toContain(`missing attribute ${gltfName}`);
    warn.mockRestore();
  });
});

describe('MascotEngine with a real GLB through GLTFLoader', () => {
  // Mesh renamed so the lookup can only succeed if GLTFLoader names the Mesh object after its node.
  const parse = async (glb: Uint8Array) => {
    const bytes = patchGlbJson(glb, (j) => { (j.meshes as Array<{ name?: string }>)[0]!.name = 'not-body'; });
    const buf = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
    return new GLTFLoader().parseAsync(buf, '');
  };

  test('GLTFLoader names the body Mesh after its node and lowercases _REGION', async () => {
    const gltf = await parse(await buildFixtureGlb());
    const body = gltf.scene.getObjectByName('body') as THREE.Mesh;
    expect(body.isMesh).toBe(true);
    expect(body.userData.plushee.name).toBe('fixture');
    for (const a of ['position', 'normal', 'uv', '_region']) expect(body.geometry.getAttribute(a)).toBeDefined();
  });

  test('the engine mounts the fixture GLB and bakes the node offset', async () => {
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer, loadGltf: async () => parse(await buildFixtureGlb({ bodyOffsetY: 3 })) });
    await expect(e.load('/fixture.glb')).resolves.toBe(true);
    expect(e.mascotName).toBe('fixture');
    const g = e.debugBody!.geometry;
    g.computeBoundingBox();
    expect(g.boundingBox!.min.y).toBeCloseTo(3, 5);
    expect(g.groups.map((x) => x.count)).toEqual([12, 0]); // the one region-b vertex never wins a face vote
  });

  test('a two-primitive body (a Group after GLTFLoader) falls back', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer, loadGltf: async () => parse(await buildFixtureGlb({ twoPrimitives: true })) });
    await e.load('/x.glb');
    expect(e.mascotName).toBe('placeholder');
    expect(String(warn.mock.calls[0]![0])).toContain('PLUSHEE_CONTRACT_MISMATCH');
    warn.mockRestore();
  });
});

describe('MascotEngine hitTest at given coordinates', () => {
  test('hits the body at the canvas centre without touching gaze', () => {
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer });
    e.resize(200, 200);
    e.tick(1 / 60);
    const yaw = e.debugFrame!.yaw;
    expect(e.hitTest(0, 0)).toBe(true);
    expect(e.hitTest(0.99, 0.99)).toBe(false);
    for (let i = 0; i < 10; i++) e.tick(1 / 60);
    expect(e.debugFrame!.yaw).toBe(yaw);
  });
});

describe('MascotEngine robustness', () => {
  test('a constructor failure after the renderer exists releases its context, then rethrows', () => {
    const r = fakeRenderer();
    r.setPixelRatio = () => { throw new Error('lost'); };
    expect(() => new MascotEngine({ canvas, createRenderer: () => r })).toThrow('lost');
    expect(r.calls.dispose).toBe(1);
    expect(r.calls.forceContextLoss).toBe(1);
  });

  test('resize re-applies the device pixel ratio, capped at 2', () => {
    const ratios: number[] = [];
    const r = { ...fakeRenderer(), setPixelRatio: (x: number) => { ratios.push(x); } };
    vi.stubGlobal('devicePixelRatio', 1.5);
    const e = new MascotEngine({ canvas, createRenderer: () => r });
    vi.stubGlobal('devicePixelRatio', 3); // moved to a denser screen
    e.resize(200, 200);
    expect(ratios).toEqual([1.5, 2]);
    vi.unstubAllGlobals();
  });

  test('cancelLoad keeps the current mascot; a pending load that resolves later does not mount', async () => {
    let resolve!: (v: { scene: THREE.Object3D }) => void;
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer, loadGltf: () => new Promise((res) => { resolve = res; }) });
    const pending = e.load('/otter.glb');
    e.cancelLoad();
    resolve({ scene: sceneWith('otter') });
    expect(await pending).toBe(false);
    expect(e.mascotName).toBe('placeholder');
  });

  test('a palette change recolours the same materials; a preset change recreates them', () => {
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer });
    const [a, b] = e.debugMaterials;
    e.setPalette({ a: '#7fd3ad', b: '#fbf4df' });
    expect(e.debugMaterials[0]).toBe(a);
    expect(e.debugMaterials[1]).toBe(b);
    expect(a!.color.getHexString()).toBe('7fd3ad');
    const fresh = createPresetMaterials('plush', { a: '#7fd3ad', b: '#fbf4df' });
    expect(a!.sheenColor.equals(fresh[0].sheenColor)).toBe(true);
    expect(b!.color.equals(fresh[1].color)).toBe(true);
    // the error tint lerps from the new base colour
    e.setState('error');
    for (let i = 0; i < 120; i++) e.tick(1 / 60);
    expect(a!.color.equals(fresh[0].color)).toBe(false);
    e.setState('idle');
    for (let i = 0; i < 600; i++) e.tick(1 / 60);
    expect(a!.color.getHexString()).toBe('7fd3ad');
    e.setMaterial('vinyl');
    expect(e.debugMaterials[0]).not.toBe(a);
    expect(e.debugMaterials[0]!.clearcoat).toBe(1);
  });
});

describe('MascotEngine polish', () => {
  test('all sparks share one geometry, disposed once', () => {
    const e = new MascotEngine({ canvas, createRenderer: fakeRenderer });
    const g = e.debugSparks[0]!.geometry;
    expect(e.debugSparks.every((s) => s.geometry === g)).toBe(true);
    const spy = vi.spyOn(g, 'dispose');
    e.dispose();
    expect(spy).toHaveBeenCalledTimes(1);
  });

  test('precompile awaits compileAsync when the renderer has it, and swallows its errors', async () => {
    const seen: unknown[][] = [];
    const ok = { ...fakeRenderer(), compileAsync: async (...a: unknown[]) => { seen.push(a); } };
    const e = new MascotEngine({ canvas, createRenderer: () => ok });
    await e.precompile();
    expect(seen).toEqual([[e.scene, e.camera]]);
    const bad = { ...fakeRenderer(), compileAsync: () => Promise.reject(new Error('no KHR_parallel_shader_compile')) };
    await expect(new MascotEngine({ canvas, createRenderer: () => bad }).precompile()).resolves.toBeUndefined();
    await expect(new MascotEngine({ canvas, createRenderer: fakeRenderer }).precompile()).resolves.toBeUndefined();
  });
});
