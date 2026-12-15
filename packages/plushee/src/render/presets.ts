import * as THREE from 'three';
import type { Palette } from '../contract/types';
import { sharedFuzz } from './textures';

export type PresetName = 'plush' | 'vinyl';
export const PRESETS: readonly PresetName[] = ['plush', 'vinyl'];

const sheenOf = (c: THREE.Color) => c.clone().lerp(new THREE.Color(1, 1, 1), 0.55);

function one(preset: PresetName, hex: string): THREE.MeshPhysicalMaterial {
  const c = new THREE.Color(hex);
  if (preset === 'plush') {
    return new THREE.MeshPhysicalMaterial({
      color: c,
      roughness: 1,
      metalness: 0,
      sheen: 1,
      sheenRoughness: 0.45,
      sheenColor: sheenOf(c),
      normalMap: sharedFuzz(),
      normalScale: new THREE.Vector2(0.3, 0.3),
      envMapIntensity: 0.6,
    });
  }
  return new THREE.MeshPhysicalMaterial({
    color: c,
    roughness: 0.3,
    metalness: 0,
    clearcoat: 1,
    clearcoatRoughness: 0.05,
    envMapIntensity: 1,
  });
}

/** [region a, region b] materials for a preset. */
export function createPresetMaterials(preset: PresetName, palette: Palette): [THREE.MeshPhysicalMaterial, THREE.MeshPhysicalMaterial] {
  return [one(preset, palette.a), one(preset, palette.b)];
}

/** Recolour preset materials in place (no new materials, so no shader recompile). */
export function recolorPresetMaterials(mats: readonly THREE.MeshPhysicalMaterial[], palette: Palette): void {
  [palette.a, palette.b].forEach((hex, i) => {
    const m = mats[i];
    if (!m) return;
    m.color.set(hex);
    if (m.sheen > 0) m.sheenColor.copy(sheenOf(m.color));
  });
}
