import * as THREE from 'three';
import type { MascotContract } from '../contract/types';

/** Procedural fallback mascot used when a GLB fails to load or breaks the contract. */
export function placeholder(): { geometry: THREE.BufferGeometry; contract: MascotContract } {
  const g = new THREE.SphereGeometry(1, 72, 56);
  const p = g.attributes.position as THREE.BufferAttribute;
  const region = new Float32Array(p.count);
  for (let i = 0; i < p.count; i++) {
    const y = p.getY(i);
    const k = y < 0 ? 1 + 0.12 * -y : 1 - 0.06 * y;
    p.setX(i, p.getX(i) * k);
    p.setZ(i, p.getZ(i) * k * 0.94);
    p.setY(i, y * 0.95 + 1);
    region[i] = p.getZ(i) > 0.55 && y < -0.1 ? 1 : 0; // belly patch
  }
  g.setAttribute('_region', new THREE.BufferAttribute(region, 1));
  g.computeVertexNormals();
  const contract: MascotContract = {
    contract: 1,
    name: 'placeholder',
    palette: { a: '#ff9466', b: '#ffe6cf' },
    height: 2,
    pivot: [0, 0, 0],
    eyes: [
      { pos: [-0.32, 1.12, 0.86], normal: [-0.32, 0.12, 0.94], radius: 0.15 },
      { pos: [0.32, 1.12, 0.86], normal: [0.32, 0.12, 0.94], radius: 0.15 },
    ],
    mouth: { pos: [0, 0.97, 0.93], normal: [0, 0, 1] },
    cheeks: [
      { pos: [-0.53, 0.97, 0.8], normal: [-0.55, 0, 0.84] },
      { pos: [0.53, 0.97, 0.8], normal: [0.55, 0, 0.84] },
    ],
  };
  return { geometry: g, contract };
}
