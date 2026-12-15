import { WebIO } from '@gltf-transform/core';
import { describe, expect, test, vi } from 'vitest';
import { MAX_GLB_BYTES } from '../src/contract/types';
import { validateGlb } from '../src/validate/index';
import { GOOD_EXTRAS, buildFixtureGlb, patchGlbJson } from './fixtures';

describe('validateGlb', () => {
  test('valid fixture passes', async () => {
    const r = await validateGlb(await buildFixtureGlb());
    expect(r).toEqual({ ok: true, errors: [], contract: expect.objectContaining({ name: 'fixture' }) });
  });
  test('missing extras', async () => {
    const r = await validateGlb(await buildFixtureGlb({ extras: null }));
    expect(r.ok).toBe(false);
    expect(r.errors.join()).toMatch(/plushee/);
  });
  test.each(['NORMAL', 'TEXCOORD_0', '_REGION'] as const)('missing %s', async (a) => {
    const r = await validateGlb(await buildFixtureGlb({ dropAttribute: a }));
    expect(r.ok).toBe(false);
    expect(r.errors.join()).toContain(a);
  });
  test('materials are rejected', async () => {
    const r = await validateGlb(await buildFixtureGlb({ withMaterial: true }));
    expect(r.errors.join()).toMatch(/material/);
  });
  test('over 1 MB rejected', async () => {
    const r = await validateGlb(await buildFixtureGlb({ padBytes: 1_100_000 }));
    expect(r.errors.join()).toMatch(/1 MB/);
  });
  test('bad contract version rejected', async () => {
    const r = await validateGlb(await buildFixtureGlb({ extras: { ...GOOD_EXTRAS, contract: 9 } }));
    expect(r.errors.join()).toMatch(/version/);
  });
  test('garbage bytes do not throw', async () => {
    const r = await validateGlb(new Uint8Array([1, 2, 3]));
    expect(r.ok).toBe(false);
  });
  test('block on the root node instead of body is rejected', async () => {
    const r = await validateGlb(await buildFixtureGlb({ extrasOn: 'root' }));
    expect(r.errors.join()).toMatch(/must be on node "body"/);
  });
  test('duplicate block is rejected', async () => {
    const r = await validateGlb(await buildFixtureGlb({ extrasOn: 'both' }));
    expect(r.errors.join()).toMatch(/nowhere else/);
  });
  test('multi-primitive body is rejected', async () => {
    const r = await validateGlb(await buildFixtureGlb({ twoPrimitives: true }));
    expect(r.errors.join()).toMatch(/exactly 1 primitive/);
  });
  test('compressed GLB is rejected with a fix hint', async () => {
    const r = await validateGlb(await buildFixtureGlb({ requiredExtension: 'EXT_meshopt_compression' }));
    expect(r.ok).toBe(false);
    expect(r.errors.join()).toMatch(/--compress false/);
  });
  describe('engine-mountability', () => {
    type J = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
    const patched = async (edit: (j: J) => void) => validateGlb(patchGlbJson(await buildFixtureGlb(), edit));
    const bodyIdx = (j: J) => j.nodes.findIndex((n: J) => n.name === 'body');

    test('body not reachable from the default scene is rejected', async () => {
      const r = await patched((j) => { j.scenes[0].nodes = []; });
      expect(r.ok).toBe(false);
      expect(r.errors.join()).toMatch(/reachable from the default scene/);
    });
    test.each([0, 1, 2, 3])('non-triangle primitive mode %i is rejected', async (mode) => {
      const r = await patched((j) => { j.meshes[0].primitives[0].mode = mode; });
      expect(r.errors.join()).toMatch(/triangle/);
    });
    test.each([4, 5, 6])('triangle primitive mode %i is allowed', async (mode) => {
      const r = await patched((j) => { j.meshes[0].primitives[0].mode = mode; });
      expect(r.errors.join()).not.toMatch(/triangle/);
    });
    test('body carrying a camera is rejected', async () => {
      const r = await patched((j) => {
        j.cameras = [{ type: 'perspective', perspective: { yfov: 1, znear: 0.1 } }];
        j.nodes[bodyIdx(j)].camera = 0;
      });
      expect(r.errors.join()).toMatch(/camera or light/);
    });
    test('body carrying a punctual light is rejected', async () => {
      const r = await patched((j) => {
        j.extensionsUsed = ['KHR_lights_punctual'];
        j.extensions = { KHR_lights_punctual: { lights: [{ type: 'point' }] } };
        j.nodes[bodyIdx(j)].extensions = { KHR_lights_punctual: { light: 0 } };
      });
      expect(r.errors.join()).toMatch(/camera or light/);
    });
    test('_REGION that is not SCALAR is rejected', async () => {
      const r = await patched((j) => {
        const a = j.accessors[j.meshes[0].primitives[0].attributes._REGION];
        a.type = 'VEC2';
        a.count = 2;
      });
      expect(r.errors.join()).toMatch(/_REGION must be SCALAR/);
    });
    test('attribute count differing from POSITION is rejected', async () => {
      const r = await patched((j) => { j.accessors[j.meshes[0].primitives[0].attributes.TEXCOORD_0].count = 3; });
      expect(r.errors.join()).toMatch(/TEXCOORD_0 has 3 elements; POSITION has 4/);
    });
    test('more than one mesh is rejected', async () => {
      const r = await validateGlb(await buildFixtureGlb({ extraMesh: true }));
      expect(r.errors.join()).toMatch(/exactly 1 mesh/);
    });
  });
  test('oversize files are rejected without being parsed', async () => {
    const spy = vi.spyOn(WebIO.prototype, 'readBinary');
    const r = await validateGlb(new Uint8Array(MAX_GLB_BYTES + 1));
    expect(r.ok).toBe(false);
    expect(r.errors).toHaveLength(1);
    expect(r.errors[0]).toMatch(/limit is 1 MB/);
    expect(spy).not.toHaveBeenCalled();
    spy.mockRestore();
  });
});
