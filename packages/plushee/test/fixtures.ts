import { Document, WebIO } from '@gltf-transform/core';

export const GOOD_EXTRAS = {
  contract: 1,
  name: 'fixture',
  palette: { a: '#ff9466', b: '#ffe6cf' },
  height: 2,
  pivot: [0, 0, 0],
  eyes: [
    { pos: [-0.3, 1.2, 0.5], normal: [0, 0, 1], radius: 0.1 },
    { pos: [0.3, 1.2, 0.5], normal: [0, 0, 1], radius: 0.1 },
  ],
  mouth: { pos: [0, 1.0, 0.55], normal: [0, 0, 1] },
};

export interface FixtureOptions {
  extras?: Record<string, unknown> | null;
  dropAttribute?: 'NORMAL' | 'TEXCOORD_0' | '_REGION';
  withMaterial?: boolean;
  padBytes?: number;
  /** Where the plushee block goes. Contract: 'body'. */
  extrasOn?: 'body' | 'root' | 'both';
  twoPrimitives?: boolean;
  bodyOffsetY?: number;
  requiredExtension?: string;
  extraMesh?: boolean;
}

/** Tetrahedron "mascot": tiny but structurally a valid contract GLB. */
export async function buildFixtureGlb(o: FixtureOptions = {}): Promise<Uint8Array> {
  const doc = new Document();
  const buf = doc.createBuffer();
  const pos = new Float32Array([0, 0, 0.6, -0.6, 0, -0.3, 0.6, 0, -0.3, 0, 2, 0]);
  const nrm = new Float32Array([0, -1, 1, -1, -1, -0.5, 1, -1, -0.5, 0, 1, 0]);
  const uv = new Float32Array([0.5, 0, 0, 0, 1, 0, 0.5, 1]);
  const reg = new Float32Array([0, 0, 1, 0]);
  const idx = new Uint16Array([0, 1, 2, 0, 3, 1, 1, 3, 2, 2, 3, 0]);
  const prim = doc.createPrimitive()
    .setIndices(doc.createAccessor().setType('SCALAR').setArray(idx).setBuffer(buf))
    .setAttribute('POSITION', doc.createAccessor().setType('VEC3').setArray(pos).setBuffer(buf));
  const attrs: Record<string, [Float32Array, 'VEC2' | 'VEC3' | 'SCALAR']> = {
    NORMAL: [nrm, 'VEC3'],
    TEXCOORD_0: [uv, 'VEC2'],
    _REGION: [reg, 'SCALAR'],
  };
  for (const [name, [arr, type]] of Object.entries(attrs)) {
    if (name === o.dropAttribute) continue;
    prim.setAttribute(name, doc.createAccessor().setType(type).setArray(arr).setBuffer(buf));
  }
  if (o.withMaterial) prim.setMaterial(doc.createMaterial('m'));
  if (o.padBytes) {
    // An unattached accessor still gets written to the binary buffer, which inflates file size.
    doc.createAccessor('pad').setType('SCALAR').setArray(new Float32Array(o.padBytes / 4)).setBuffer(buf);
  }
  const mesh = doc.createMesh('body').addPrimitive(prim);
  if (o.twoPrimitives) mesh.addPrimitive(prim.clone());
  const bodyNode = doc.createNode('body').setMesh(mesh).setTranslation([0, o.bodyOffsetY ?? 0, 0]);
  const root = doc.createNode('mascot').addChild(bodyNode);
  if (o.extraMesh) root.addChild(doc.createNode('other').setMesh(doc.createMesh('other').addPrimitive(prim.clone())));
  const block = { plushee: o.extras ?? GOOD_EXTRAS };
  const on = o.extrasOn ?? 'body';
  if (o.extras !== null) {
    if (on !== 'root') bodyNode.setExtras(block);
    if (on !== 'body') root.setExtras(block);
  }
  doc.createScene('scene').addChild(root);
  const bytes = await new WebIO().writeBinary(doc);
  const ext = o.requiredExtension;
  return ext ? patchGlbJson(bytes, (j) => { j.extensionsUsed = [ext]; j.extensionsRequired = [ext]; }) : bytes;
}

/** Rewrites a GLB's JSON chunk: fakes files gltf-transform won't author without the extension installed. */
export function patchGlbJson(glb: Uint8Array, edit: (json: Record<string, unknown>) => void): Uint8Array {
  const view = new DataView(glb.buffer, glb.byteOffset, glb.byteLength);
  const jsonLen = view.getUint32(12, true);
  const json = JSON.parse(new TextDecoder().decode(glb.subarray(20, 20 + jsonLen))) as Record<string, unknown>;
  edit(json);
  let text = JSON.stringify(json);
  while (text.length % 4) text += ' ';
  const jsonBytes = new TextEncoder().encode(text);
  const rest = glb.subarray(20 + jsonLen);
  const out = new Uint8Array(20 + jsonBytes.length + rest.length);
  const ov = new DataView(out.buffer);
  out.set(glb.subarray(0, 12));
  ov.setUint32(8, out.length, true);
  ov.setUint32(12, jsonBytes.length, true);
  ov.setUint32(16, 0x4e4f534a, true); // 'JSON'
  out.set(jsonBytes, 20);
  out.set(rest, 20 + jsonBytes.length);
  return out;
}
