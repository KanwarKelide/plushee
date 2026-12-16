import * as THREE from 'three';
import { describe, expect, test } from 'vitest';
import { buildFace, faceInk } from '../src/render/face';
import { placeholder } from '../src/render/placeholder';
import { faceOnRegionB, splitByRegion } from '../src/render/region';
import { GOOD_EXTRAS } from './fixtures';
import type { MascotContract } from '../src/contract/types';

describe('splitByRegion', () => {
  test('orders faces into two groups by majority region', () => {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 1, 0, 0, 0, 1, 0, 1, 1, 0], 3));
    g.setAttribute('_region', new THREE.Float32BufferAttribute([1, 1, 1, 0], 1));
    g.setIndex([3, 2, 1, 0, 1, 2]); // face (3,2,1) has regions (0,1,1) -> b; face (0,1,2) has (1,1,1) -> b
    splitByRegion(g);
    expect(g.groups).toEqual([
      { start: 0, count: 0, materialIndex: 0 },
      { start: 0, count: 6, materialIndex: 1 },
    ]);
  });
  test('geometry without _region becomes all region a', () => {
    const g = new THREE.BoxGeometry().toNonIndexed();
    splitByRegion(g);
    expect(g.groups[0]!.count).toBe(36);
    expect(g.groups[1]!.count).toBe(0);
  });
});

describe('splitByRegion partial triangles', () => {
  test('ignores a trailing partial triangle', () => {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 1, 0, 0, 0, 1, 0, 1, 1, 0], 3));
    g.setIndex([0, 1, 2, 1, 2, 3, 0]);
    splitByRegion(g);
    expect(g.index!.count).toBe(6);
    expect(Array.from(g.index!.array).every((v) => Number.isInteger(v))).toBe(true);
    expect(g.groups[0]!.count + g.groups[1]!.count).toBe(6);
  });
});

describe('buildFace', () => {
  test('eyes sit on anchors facing their normals', () => {
    const face = buildFace(GOOD_EXTRAS as unknown as MascotContract);
    const [l] = face.eyes;
    expect(l!.group.position.toArray()).toEqual([-0.3, 1.2, 0.5]);
    const z = new THREE.Vector3(0, 0, 1).applyQuaternion(l!.group.quaternion);
    expect(z.z).toBeCloseTo(1, 5);
    expect(l!.pivot.parent).toBe(l!.group);
    expect(face.mouth.position.toArray()).toEqual([0, 1.0, 0.55]);
    expect(face.mouthSmile.parent).toBe(face.mouth);
    expect(face.mouthSmile.visible).toBe(true);
    expect(face.mouthO.visible).toBe(false);
  });
});

describe('face proportions (look test)', () => {
  test('mouth, cheek and cheek lift scale from the eye radius', () => {
    const c = { ...(GOOD_EXTRAS as unknown as MascotContract), cheeks: [{ pos: [-0.5, 1, 0.5], normal: [0, 0, 1] }, { pos: [0.5, 1, 0.5], normal: [0, 0, 1] }] } as MascotContract;
    const r = c.eyes[0].radius;
    const face = buildFace(c);
    const smile = face.mouthSmile.geometry as THREE.TorusGeometry;
    expect(smile.parameters.radius).toBeCloseTo(r * 0.4, 6);
    const cheek = face.cheeks[0]!;
    expect((cheek.geometry as THREE.CircleGeometry).parameters.radius).toBeCloseTo(r * 0.733, 6);
    expect(cheek.position.z - 0.5).toBeCloseTo(r * 0.267, 6);
  });
});

describe('faceInk', () => {
  test('cream face on dark bodies, dark face otherwise', () => {
    expect(faceInk({ a: '#1b2340', b: '#e8ecf5' }).ink).toBe('#fff4e6');
    expect(faceInk({ a: '#000000', b: '#ffffff' }).ink).toBe('#fff4e6');
    expect(faceInk({ a: '#ff9466', b: '#ffe6cf' }).ink).toBe('#2b1e1a');
  });
  // Crossover where cream (#fff4e6, L~0.917) and dark (#2b1e1a, L~0.015) inks give equal contrast: L = 0.20.
  const cases: Array<[string, string]> = [
    ['#1b2340', '#fff4e6'],
    ['#000000', '#fff4e6'],
    ['#555555', '#fff4e6'], // L ~ 0.091
    ['#ff9466', '#2b1e1a'],
    ['#ff0000', '#2b1e1a'], // L ~ 0.213
    ['#808080', '#2b1e1a'], // L ~ 0.216
  ];
  test('switches at the contrast crossover (L = 0.20)', () => {
    for (const [a, ink] of cases) expect(faceInk({ a, b: '#ffffff' }).ink, a).toBe(ink);
  });
  test('gives the same answers with colour management off', () => {
    const was = THREE.ColorManagement.enabled;
    THREE.ColorManagement.enabled = false;
    try {
      for (const [a, ink] of cases) expect(faceInk({ a, b: '#ffffff' }).ink, a).toBe(ink);
    } finally {
      THREE.ColorManagement.enabled = was;
    }
  });
});

describe('placeholder', () => {
  test('is a valid contract with a body geometry', () => {
    const p = placeholder();
    expect(p.contract.contract).toBe(1);
    expect(p.geometry.getAttribute('_region')).toBeDefined();
    expect(p.geometry.getAttribute('uv')).toBeDefined();
  });
});

describe('face on region b', () => {
  // Four vertices: two at the eyes, two far away (always region a).
  const eye = (x: number) => ({ pos: [x, 1, 0.5] as [number, number, number], normal: [0, 0, 1] as [number, number, number], radius: 0.1 });
  const geo = (eyeRegion: number) => {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute([-0.2, 1, 0.5, 0.2, 1, 0.5, 0, 0, -0.5, 0, 2, -0.5], 3));
    g.setAttribute('_region', new THREE.Float32BufferAttribute([eyeRegion, eyeRegion, 0, 0], 1));
    return g;
  };
  test('faceOnRegionB reads the region under the eyes', () => {
    expect(faceOnRegionB(geo(1), [eye(-0.2), eye(0.2)])).toBe(true);
    expect(faceOnRegionB(geo(0), [eye(-0.2), eye(0.2)])).toBe(false);
  });
  test('no _region means region a', () => {
    const g = geo(1);
    g.deleteAttribute('_region');
    expect(faceOnRegionB(g, [eye(-0.2), eye(0.2)])).toBe(false);
  });
  test('faceInk follows the colour under the face', () => {
    // Navy penguin with its face on the white patch: dark ink, not cream.
    expect(faceInk({ a: '#3d4f7d', b: '#f4f6fb' }, true).ink).toBe('#2b1e1a');
    expect(faceInk({ a: '#3d4f7d', b: '#f4f6fb' }, false).ink).toBe('#fff4e6');
  });
});
