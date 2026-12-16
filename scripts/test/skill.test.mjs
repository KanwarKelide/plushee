// Guards from ADR 0001: the skill picks via index.json inside the user's agent, calls no API of ours,
// and ships no ip-as-logo files. Run: node --test scripts/test/*.test.mjs
import { execFileSync } from 'node:child_process';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import assert from 'node:assert/strict';

const dir = new URL('../../skills/plushee/', import.meta.url);
// Windows checkouts may have CRLF line endings.
const read = () => readFileSync(new URL('SKILL.md', dir), 'utf8').replace(/\r\n/g, '\n');

test('the skill folder holds only SKILL.md', () => {
  assert.deepEqual(readdirSync(dir), ['SKILL.md']);
});

test('frontmatter names the skill and says when to use it', () => {
  const m = read().match(/^---\n([\s\S]*?)\n---\n/);
  assert.ok(m, 'frontmatter missing');
  assert.match(m[1], /^name: plushee$/m);
  assert.match(m[1], /^description: .{40,}$/m);
});

test('no ip-as-logo content and no URLs except this repo', () => {
  const s = read();
  assert.doesNotMatch(s, /ip-as-logo/i);
  for (const url of s.match(/https?:\/\/[^\s)>"'`]+/g) ?? []) {
    assert.match(url, /^https:\/\/(github\.com\/KanwarKelide\/plushee|kanwarkelide\.github\.io\/plushee)/, url);
  }
});

test('uses the CLI for picking and copying', () => {
  const s = read();
  assert.match(s, /npx plushee list --json/);
  assert.match(s, /npx plushee add /);
});

test('names every runtime state', () => {
  const motion = readFileSync(new URL('../../packages/plushee/src/motion/motion.ts', import.meta.url), 'utf8');
  const states = [...motion.match(/export type MascotState = ([^;]+);/)[1].matchAll(/'([a-z]+)'/g)].map((x) => x[1]);
  assert.ok(states.length >= 4);
  for (const st of states) assert.match(read(), new RegExp(`'${st}'`), st);
});

test('the repo offers exactly one skill to `npx skills add`', () => {
  // The skills CLI also scans .claude/skills/, so a vendored third-party skill there would be offered too.
  const tracked = execFileSync('git', ['ls-files'], { encoding: 'utf8' }).split('\n');
  assert.deepEqual(tracked.filter((f) => /(^|\/)SKILL\.md$/.test(f)), ['skills/plushee/SKILL.md']);
});
