import * as THREE from 'three';
import type { Anchor, MascotContract, Palette } from '../contract/types';

export interface EyeParts {
  /** Holds the anchor placement. Never rotate it per frame. */
  group: THREE.Group;
  /** Child of group; the engine animates this one (droop). */
  pivot: THREE.Group;
  open: THREE.Group;
  arc: THREE.Mesh;
  side: -1 | 1;
  /** Anchor position; the engine slides x with the head turn (look-test eye shift). */
  base: THREE.Vector3;
}

export interface Face {
  root: THREE.Group;
  eyes: [EyeParts, EyeParts];
  /** Anchor group for the mouth; its children are animated, never it. */
  mouth: THREE.Group;
  mouthSmile: THREE.Mesh;
  mouthO: THREE.Mesh;
  cheeks: THREE.Mesh[];
  dots: THREE.Mesh[];
  /** Eyes, mouth and dots. Recoloured per palette by faceInk(). */
  ink: THREE.MeshBasicMaterial;
  /** Eye sparkle. */
  spark: THREE.MeshBasicMaterial;
  materials: THREE.Material[];
}

/** WCAG relative luminance of a #rrggbb colour, computed by hand so it ignores THREE.ColorManagement. */
function luminance(hex: string): number {
  const lin = (i: number) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * lin(1) + 0.7152 * lin(3) + 0.0722 * lin(5);
}

/**
 * Face colours that stay visible on the colour under the face (design D5): cream ink on dark.
 * That colour is a, or b when the eyes sit on region b (a penguin's white face patch).
 * 0.20 is the contrast crossover between cream #fff4e6 (L~0.917) and dark #2b1e1a (L~0.015).
 */
export function faceInk(p: Palette, onB = false): { ink: string; spark: string } {
  return luminance(onB ? p.b : p.a) < 0.2 ? { ink: '#fff4e6', spark: '#2b1e1a' } : { ink: '#2b1e1a', spark: '#ffffff' };
}

const Z = new THREE.Vector3(0, 0, 1);

function place(obj: THREE.Object3D, a: Anchor, lift = 0) {
  const n = new THREE.Vector3(...a.normal).normalize();
  obj.position.set(...a.pos).addScaledVector(n, lift);
  obj.quaternion.setFromUnitVectors(Z, n);
}

export function buildFace(c: MascotContract): Face {
  const dark = new THREE.MeshBasicMaterial({ color: '#2b1e1a' });
  const white = new THREE.MeshBasicMaterial({ color: '#ffffff' });
  const cheekM = new THREE.MeshBasicMaterial({ color: '#ff7a8a', transparent: true, opacity: 0.5, depthWrite: false });
  const root = new THREE.Group();
  const eyes = c.eyes.map((e, idx) => {
    const r = e.radius;
    const group = new THREE.Group();
    place(group, e);
    const pivot = new THREE.Group();
    group.add(pivot);
    const open = new THREE.Group();
    const ball = new THREE.Mesh(new THREE.SphereGeometry(1, 24, 16), dark);
    ball.scale.set(r * 0.75, r, r * 0.4);
    const spark = new THREE.Mesh(new THREE.SphereGeometry(r * 0.22, 12, 8), white);
    spark.position.set(r * 0.2, r * 0.37, r * 0.4);
    open.add(ball, spark);
    const arc = new THREE.Mesh(new THREE.TorusGeometry(r * 0.57, r * 0.19, 10, 24, Math.PI), dark);
    arc.position.set(0, -r * 0.2, r * 0.25);
    arc.visible = false;
    pivot.add(open, arc);
    root.add(group);
    return { group, pivot, open, arc, side: (idx === 0 ? -1 : 1) as -1 | 1, base: group.position.clone() };
  }) as unknown as [EyeParts, EyeParts];
  const mr = c.eyes[0].radius * 0.4;
  const mouth = new THREE.Group();
  place(mouth, c.mouth);
  const mouthSmile = new THREE.Mesh(new THREE.TorusGeometry(mr, mr * 0.33, 10, 20, Math.PI), dark);
  mouthSmile.rotation.z = Math.PI; // arc opens upward = smile; the engine sets 0 for a frown
  const mouthO = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 12), dark);
  mouthO.scale.set(mr * 0.75, mr * 0.9, mr * 0.5);
  mouthO.visible = false;
  mouth.add(mouthSmile, mouthO);
  root.add(mouth);
  const cheeks: THREE.Mesh[] = [];
  for (const ch of c.cheeks ?? []) {
    const m = new THREE.Mesh(new THREE.CircleGeometry(c.eyes[0].radius * 0.733, 24), cheekM);
    place(m, ch, c.eyes[0].radius * 0.267); // look test: 0.04 in front at eye radius 0.15
    cheeks.push(m);
    root.add(m);
  }
  const dots = [0, 1, 2].map((i) => {
    const d = new THREE.Mesh(new THREE.SphereGeometry(c.height * 0.0375, 16, 12), dark);
    d.position.set((i - 1) * c.height * 0.12, c.height * 1.15, 0);
    d.scale.setScalar(0);
    root.add(d);
    return d;
  });
  return { root, eyes, mouth, mouthSmile, mouthO, cheeks, dots, ink: dark, spark: white, materials: [dark, white, cheekM] };
}
