import * as THREE from 'three';

/** Tileable value-noise heightfield in [0,1]. */
export function heights(n: number, g: number, oct: number, seed: number): Float32Array {
  let r = seed;
  const rnd = () => (r = (r * 16807) % 2147483647) / 2147483647;
  const H = new Float32Array(n * n);
  let amp = 1, tot = 0;
  for (let o = 0; o < oct; o++) {
    const G = g << o;
    const grid = new Float32Array(G * G).map(() => rnd());
    for (let y = 0; y < n; y++) {
      for (let x = 0; x < n; x++) {
        const fx = (x / n) * G, fy = (y / n) * G;
        const x0 = Math.floor(fx), y0 = Math.floor(fy);
        const tx = fx - x0, ty = fy - y0;
        const sx = tx * tx * (3 - 2 * tx), sy = ty * ty * (3 - 2 * ty);
        const x1 = (x0 + 1) % G, y1 = (y0 + 1) % G;
        const a = grid[y0 * G + x0]!, b = grid[y0 * G + x1]!, c = grid[y1 * G + x0]!, d = grid[y1 * G + x1]!;
        H[y * n + x]! += amp * ((a * (1 - sx) + b * sx) * (1 - sy) + (c * (1 - sx) + d * sx) * sy);
      }
    }
    tot += amp;
    amp *= 0.5;
  }
  for (let i = 0; i < H.length; i++) H[i] = H[i]! / tot;
  return H;
}

export function normalTexture(H: Float32Array, n: number, strength: number, repeat: number): THREE.DataTexture {
  const d = new Uint8Array(n * n * 4);
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      const l = H[y * n + ((x - 1 + n) % n)]!, r = H[y * n + ((x + 1) % n)]!;
      const u = H[((y - 1 + n) % n) * n + x]!, w = H[((y + 1) % n) * n + x]!;
      const nx = (l - r) * strength, ny = (u - w) * strength, L = Math.hypot(nx, ny, 1);
      const i = (y * n + x) * 4;
      d[i] = ((nx / L) * 0.5 + 0.5) * 255;
      d[i + 1] = ((ny / L) * 0.5 + 0.5) * 255;
      d[i + 2] = ((1 / L) * 0.5 + 0.5) * 255;
      d[i + 3] = 255;
    }
  }
  const t = new THREE.DataTexture(d, n, n);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(repeat, repeat);
  t.magFilter = THREE.LinearFilter;
  t.minFilter = THREE.LinearMipmapLinearFilter;
  t.generateMipmaps = true;
  t.needsUpdate = true;
  return t;
}

let fuzz: THREE.DataTexture | null = null;
/** Plush fuzz normal map, generated once per page (values approved in the look test). */
export function sharedFuzz(): THREE.DataTexture {
  if (!fuzz) fuzz = normalTexture(heights(256, 64, 2, 7), 256, 4, 6);
  return fuzz;
}

let shadow: THREE.DataTexture | null = null;
/** Soft contact-shadow sprite (radial alpha falloff), generated once per page. Ported from the look test. */
export function sharedShadow(): THREE.DataTexture {
  if (shadow) return shadow;
  const n = 64;
  const d = new Uint8Array(n * n * 4);
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      const r = Math.min(1, Math.hypot(x + 0.5 - n / 2, y + 0.5 - n / 2) / (n / 2));
      const i = (y * n + x) * 4;
      d[i] = 0;
      d[i + 1] = 0;
      d[i + 2] = 0;
      d[i + 3] = Math.round(255 * 0.35 * (1 - r));
    }
  }
  shadow = new THREE.DataTexture(d, n, n);
  shadow.magFilter = THREE.LinearFilter;
  shadow.minFilter = THREE.LinearFilter;
  shadow.needsUpdate = true;
  return shadow;
}
