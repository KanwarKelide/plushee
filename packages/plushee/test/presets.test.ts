import * as THREE from 'three';
import { describe, expect, test } from 'vitest';
import { createPresetMaterials } from '../src/render/presets';
import { heights, sharedFuzz, sharedShadow } from '../src/render/textures';

describe('textures', () => {
  test('heights are deterministic and normalised', () => {
    const a = heights(32, 4, 2, 7);
    const b = heights(32, 4, 2, 7);
    expect(a).toEqual(b);
    expect(Math.min(...a)).toBeGreaterThanOrEqual(0);
    expect(Math.max(...a)).toBeLessThanOrEqual(1);
  });
  test('fuzz texture is shared and repeating', () => {
    const t = sharedFuzz();
    expect(sharedFuzz()).toBe(t);
    expect(t.wrapS).toBe(THREE.RepeatWrapping);
  });
  test('shadow sprite fades from centre to a clear edge', () => {
    const t = sharedShadow();
    expect(sharedShadow()).toBe(t);
    const d = t.image.data as Uint8Array;
    expect(d[(32 * 64 + 32) * 4 + 3]).toBeGreaterThan(60);
    expect(d[3]).toBe(0);
    expect(d[(32 * 64 + 32) * 4 + 3]).toBeCloseTo(89, -1);
    expect(t.minFilter).toBe(THREE.LinearFilter);
    // linear falloff: at r = 0.5 alpha is round(255 * 0.35 * 0.5) = 45 (quadratic would give 22)
    const x = 32 + 16; // 16.5 px from the centre of a 32 px radius -> r ~ 0.516
    const r = Math.hypot(x + 0.5 - 32, 32 + 0.5 - 32) / 32;
    expect(d[(32 * 64 + x) * 4 + 3]).toBe(Math.round(255 * 0.35 * (1 - r)));
    expect([d[(32 * 64 + 32) * 4], d[(32 * 64 + 32) * 4 + 1], d[(32 * 64 + 32) * 4 + 2]]).toEqual([0, 0, 0]);
  });
});

describe('presets', () => {
  const pal = { a: '#ff9466', b: '#ffe6cf' };
  test('plush has sheen and fuzz', () => {
    const [a, b] = createPresetMaterials('plush', pal);
    expect(a).toBeInstanceOf(THREE.MeshPhysicalMaterial);
    expect(a.sheen).toBe(1);
    expect(a.normalMap).toBe(sharedFuzz());
    expect(a.color.getHexString()).toBe('ff9466');
    expect(b.color.getHexString()).toBe('ffe6cf');
  });
  test('vinyl has clearcoat and no normal map', () => {
    const [a] = createPresetMaterials('vinyl', pal);
    expect(a.clearcoat).toBe(1);
    expect(a.normalMap).toBeNull();
  });
});
