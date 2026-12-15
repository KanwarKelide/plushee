import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { VERSION } from '../src/index';

const pkg = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8')) as {
  version: string;
  plushee: { templatesBase: string };
  repository: { url: string; directory: string };
};

test('VERSION matches package.json', () => {
  expect(VERSION).toBe(pkg.version);
});

test('templatesBase points at a templates release of this repo', () => {
  expect(pkg.plushee.templatesBase).toMatch(/^https:\/\/github\.com\/KanwarKelide\/plushee\/releases\/download\/templates-v\d+$/);
});

test('repository points at the monorepo package folder', () => {
  expect(pkg.repository.url).toBe('git+https://github.com/KanwarKelide/plushee.git');
  expect(pkg.repository.directory).toBe('packages/plushee');
});
