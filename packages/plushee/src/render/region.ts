import type * as THREE from 'three';

/** Reorder triangles so region-a faces come first, then set two material groups. */
export function splitByRegion(g: THREE.BufferGeometry): void {
  const region = g.getAttribute('_region');
  const raw = g.index ? g.index.count : g.getAttribute('position').count;
  const count = raw - (raw % 3);
  const tri = (i: number) => (g.index ? g.index.getX(i) : i);
  const a: number[] = [];
  const b: number[] = [];
  for (let f = 0; f < count; f += 3) {
    const ids = [tri(f), tri(f + 1), tri(f + 2)];
    const votes = region ? ids.reduce((s, id) => s + (region.getX(id) >= 0.5 ? 1 : 0), 0) : 0;
    (votes >= 2 ? b : a).push(...ids);
  }
  g.setIndex([...a, ...b]);
  g.clearGroups();
  g.addGroup(0, a.length, 0);
  g.addGroup(a.length, b.length, 1);
}

/**
 * True if the face sits on region b: the majority _REGION of the vertices within 1.5 eye radii of
 * either eye. A navy penguin's eyes sit on its white patch, so the face ink must read against b.
 */
export function faceOnRegionB(
  g: THREE.BufferGeometry,
  eyes: ReadonlyArray<{ pos: readonly [number, number, number]; radius: number }>,
): boolean {
  const region = g.getAttribute('_region');
  if (!region) return false;
  const pos = g.getAttribute('position');
  let b = 0;
  let n = 0;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    for (const e of eyes) {
      const r = 1.5 * e.radius;
      const dx = x - e.pos[0], dy = y - e.pos[1], dz = z - e.pos[2];
      if (dx * dx + dy * dy + dz * dz <= r * r) {
        n++;
        if (region.getX(i) >= 0.5) b++;
        break;
      }
    }
  }
  return n > 0 && b * 2 > n;
}
