import { Logger, WebIO } from '@gltf-transform/core';
import { parseContract } from '../contract/parse';
import { BODY_NODE, EXTRAS_KEY, MAX_GLB_BYTES, type MascotContract, REQUIRED_ATTRIBUTES } from '../contract/types';

export interface ValidationResult {
  ok: boolean;
  errors: string[];
  contract?: MascotContract;
}

/** The GLB JSON chunk, read before the full parse so errors can say what to fix. Null when unreadable. */
function readGlbJson(bytes: Uint8Array): Record<string, unknown> | null {
  try {
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    if (bytes.byteLength < 20 || view.getUint32(0, true) !== 0x46546c67) return null; // 'glTF'
    const len = view.getUint32(12, true);
    return JSON.parse(new TextDecoder().decode(bytes.subarray(20, 20 + len))) as Record<string, unknown>;
  } catch {
    return null;
  }
}

function requiredExtensions(json: Record<string, unknown> | null): string[] {
  const r = json?.extensionsRequired;
  return Array.isArray(r) ? r.map(String) : [];
}

/** True when any node named BODY_NODE carries a KHR_lights_punctual light (gltf-transform drops unregistered extensions). */
function bodyHasLight(json: Record<string, unknown> | null): boolean {
  const nodes = json?.nodes;
  if (!Array.isArray(nodes)) return false;
  return nodes.some((n) => {
    const node = n as { name?: unknown; extensions?: Record<string, unknown> };
    return node.name === BODY_NODE && node.extensions?.KHR_lights_punctual !== undefined;
  });
}

const TRIANGLE_MODES = [4, 5, 6];

export async function validateGlb(bytes: Uint8Array): Promise<ValidationResult> {
  const errors: string[] = [];
  if (bytes.byteLength > MAX_GLB_BYTES) return { ok: false, errors: [`file is ${bytes.byteLength} bytes; limit is 1 MB`] }; // don't parse it
  const json = readGlbJson(bytes);
  const required = requiredExtensions(json);
  if (required.length > 0) {
    errors.push(`compressed/extended GLBs are not supported (extensionsRequired: ${required.join(', ')}); export with gltf-transform optimize --compress false`);
    return { ok: false, errors };
  }
  let doc;
  try {
    doc = await new WebIO().setLogger(new Logger(Logger.Verbosity.ERROR)).readBinary(bytes);
  } catch (e) {
    return { ok: false, errors: [...errors, `not a readable GLB: ${(e as Error).message}`] };
  }
  const root = doc.getRoot();
  const extrasOf = (n: { getExtras(): object }) => (n.getExtras() as Record<string, unknown>)[EXTRAS_KEY];
  const bodies = root.listNodes().filter((n) => n.getName() === BODY_NODE);
  const holders = root.listNodes().filter((n) => extrasOf(n) !== undefined);
  let contract: MascotContract | undefined;
  if (bodies.length !== 1) {
    errors.push(`expected exactly one node named "${BODY_NODE}", found ${bodies.length}`);
  } else {
    const body = bodies[0]!;
    const prims = body.getMesh()?.listPrimitives() ?? [];
    if (prims.length !== 1) errors.push(`body mesh must have exactly 1 primitive, found ${prims.length}`);
    for (const a of REQUIRED_ATTRIBUTES) if (prims[0] && !prims[0].getAttribute(a)) errors.push(`body is missing attribute ${a}`);
    const prim = prims[0];
    if (prim) {
      if (!TRIANGLE_MODES.includes(prim.getMode())) errors.push(`body primitive must be triangles (mode 4, 5 or 6), found mode ${prim.getMode()}`);
      const posCount = prim.getAttribute('POSITION')?.getCount();
      for (const a of REQUIRED_ATTRIBUTES) {
        const acc = prim.getAttribute(a);
        if (!acc) continue;
        if (a === '_REGION' && acc.getType() !== 'SCALAR') errors.push(`_REGION must be SCALAR, found ${acc.getType()}`);
        if (posCount !== undefined && acc.getCount() !== posCount) errors.push(`${a} has ${acc.getCount()} elements; POSITION has ${posCount}`);
      }
    }
    if (body.getCamera() || bodyHasLight(json)) errors.push(`node "${BODY_NODE}" must not carry a camera or light`);
    const scene = root.getDefaultScene() ?? root.listScenes()[0];
    let reachable = false;
    scene?.traverse((n) => { if (n === body) reachable = true; });
    if (!reachable) errors.push(`node "${BODY_NODE}" must be reachable from the default scene`);
    if (holders.length !== 1 || holders[0] !== body) {
      const where = holders.map((n) => `"${n.getName()}"`).join(', ') || 'no node';
      errors.push(`extras.${EXTRAS_KEY} must be on node "${BODY_NODE}" and nowhere else (found on ${where})`);
    } else {
      const parsed = parseContract(extrasOf(body));
      if (parsed.ok) contract = parsed.contract;
      else errors.push(parsed.reason);
    }
  }
  if (root.listMeshes().length !== 1) errors.push(`GLB must contain exactly 1 mesh (the body), found ${root.listMeshes().length}`);
  if (root.listMaterials().length > 0) errors.push('GLB must not contain materials (the runtime applies presets)');
  return errors.length === 0 && contract ? { ok: true, errors: [], contract } : { ok: false, errors };
}
