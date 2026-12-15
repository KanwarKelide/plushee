export type Vec3 = [number, number, number];

export interface Anchor {
  pos: Vec3;
  normal: Vec3;
}

export interface EyeAnchor extends Anchor {
  radius: number;
}

export interface Palette {
  a: string;
  b: string;
}

export interface MascotContract {
  contract: 1;
  name: string;
  palette: Palette;
  height: number;
  pivot: Vec3;
  eyes: [EyeAnchor, EyeAnchor];
  mouth: Anchor;
  cheeks?: [Anchor, Anchor];
}

export const CONTRACT_VERSION = 1;
export const SUPPORTED_CONTRACTS: readonly [number, number] = [1, 1];
export const MAX_GLB_BYTES = 1_000_000;
export const EXTRAS_KEY = 'plushee';
export const REQUIRED_ATTRIBUTES = ['POSITION', 'NORMAL', 'TEXCOORD_0', '_REGION'] as const;

/** The contract block lives on the node named BODY_NODE; that node holds the only mesh, with exactly one primitive. */
export const BODY_NODE = 'body';

export type ErrorCode = 'PLUSHEE_CONTRACT_MISMATCH' | 'PLUSHEE_LOAD_FAILED' | 'PLUSHEE_WEBGL_UNAVAILABLE';
