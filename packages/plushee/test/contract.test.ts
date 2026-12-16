import { describe, expect, test } from 'vitest';
import { parseContract } from '../src/contract/parse';

const good = {
  contract: 1,
  name: 'otter',
  palette: { a: '#ff9466', b: '#ffe6cf' },
  height: 2,
  pivot: [0, 0, 0],
  eyes: [
    { pos: [-0.3, 1.1, 0.85], normal: [0, 0, 1], radius: 0.12 },
    { pos: [0.3, 1.1, 0.85], normal: [0, 0, 1], radius: 0.12 },
  ],
  mouth: { pos: [0, 0.95, 0.92], normal: [0, 0, 1] },
};

describe('parseContract', () => {
  test('accepts a valid v1 block', () => {
    const r = parseContract(good);
    expect(r.ok).toBe(true);
    if (r.ok) expect(r.contract.name).toBe('otter');
  });
  test('rejects unsupported version', () => {
    const r = parseContract({ ...good, contract: 2 });
    expect(r).toMatchObject({ ok: false, code: 'PLUSHEE_CONTRACT_MISMATCH' });
  });
  test('rejects missing eye', () => {
    const r = parseContract({ ...good, eyes: [good.eyes[0]] });
    expect(r.ok).toBe(false);
  });
  test('rejects bad palette colour', () => {
    expect(parseContract({ ...good, palette: { a: 'orange', b: '#fff' } }).ok).toBe(false);
  });
  test('rejects non-object', () => {
    expect(parseContract(undefined)).toMatchObject({ ok: false, code: 'PLUSHEE_CONTRACT_MISMATCH' });
  });
  test('cheeks optional but checked', () => {
    expect(parseContract({ ...good, cheeks: [{ pos: [0, 0, 0], normal: [0, 0, 1] }] }).ok).toBe(false);
  });
  test('rejects non-finite height', () => {
    expect(parseContract({ ...good, height: 1e999 }).ok).toBe(false);
  });
  test.each([-0.1, 0, Infinity])('rejects eye radius %s', (radius) => {
    const eyes = [{ ...good.eyes[0], radius }, good.eyes[1]];
    expect(parseContract({ ...good, eyes }).ok).toBe(false);
  });
  test('rejects fractional version', () => {
    expect(parseContract({ ...good, contract: 1.5 })).toMatchObject({ ok: false, code: 'PLUSHEE_CONTRACT_MISMATCH' });
  });
});
