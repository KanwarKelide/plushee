import { type MascotContract, SUPPORTED_CONTRACTS, type Vec3 } from './types';

export type ParseResult =
  | { ok: true; contract: MascotContract }
  | { ok: false; code: 'PLUSHEE_CONTRACT_MISMATCH'; reason: string };

const HEX = /^#[0-9a-fA-F]{6}$/;
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null;
const isVec3 = (v: unknown): v is Vec3 =>
  Array.isArray(v) && v.length === 3 && v.every((n) => typeof n === 'number' && Number.isFinite(n));
const isPositive = (v: unknown) => typeof v === 'number' && Number.isFinite(v) && v > 0;
const isAnchor = (v: unknown) => isObj(v) && isVec3(v.pos) && isVec3(v.normal);
const fail = (reason: string): ParseResult => ({ ok: false, code: 'PLUSHEE_CONTRACT_MISMATCH', reason });

export function parseContract(raw: unknown): ParseResult {
  if (!isObj(raw)) return fail('missing plushee block');
  const v = raw.contract;
  if (typeof v !== 'number' || !Number.isInteger(v) || v < SUPPORTED_CONTRACTS[0] || v > SUPPORTED_CONTRACTS[1]) {
    return fail(`unsupported contract version ${String(v)}`);
  }
  if (typeof raw.name !== 'string' || raw.name.length === 0) return fail('name missing');
  const pal = raw.palette;
  if (!isObj(pal) || typeof pal.a !== 'string' || typeof pal.b !== 'string' || !HEX.test(pal.a) || !HEX.test(pal.b)) {
    return fail('palette must be {a,b} as #rrggbb');
  }
  if (typeof raw.height !== 'number' || !Number.isFinite(raw.height) || !(raw.height > 0)) return fail('height must be > 0');
  if (!isVec3(raw.pivot)) return fail('pivot must be [x,y,z]');
  const eyes = raw.eyes;
  if (!Array.isArray(eyes) || eyes.length !== 2 || !eyes.every((e) => isAnchor(e) && isPositive((e as Record<string, unknown>).radius))) {
    return fail('eyes must be two anchors with radius');
  }
  if (!isAnchor(raw.mouth)) return fail('mouth anchor missing');
  if (raw.cheeks !== undefined && (!Array.isArray(raw.cheeks) || raw.cheeks.length !== 2 || !raw.cheeks.every(isAnchor))) {
    return fail('cheeks, when present, must be two anchors');
  }
  return { ok: true, contract: raw as unknown as MascotContract };
}
