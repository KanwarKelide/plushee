# Plan 4: skill, gallery and launch Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship plushee publicly: an agent skill that picks, recolours and wires a template; a gallery page with a hero GIF; a README a developer can follow in under 5 minutes; the npm package and the templates release.

**Architecture:** Everything builds on the existing runtime (`packages/plushee`) and the 12 templates (`templates/`). The CLI gains `list` (the ADR's deterministic tag-overlap fallback and the skill's way to read `index.json`). `skills/plushee/SKILL.md` is plain instructions for the user's own agent: no API of ours. `apps/gallery` is a static Vite + React page with one live mascot (one WebGL context) and PNG thumbnails. A second page, `stage.html`, drives `MascotEngine` frame by frame so thumbnails and the hero GIF are captured deterministically with headless Chrome. Tasks 1–9 are local and reversible. Tasks 10–14 are outward-facing (repo, release, Pages, npm) and each needs Kanwar's explicit go in the session.

**Tech Stack:** TypeScript (strict), React 19, three.js 0.187, Vite 6, vitest 2, tsup, playwright-core 1.66 with system Chrome, Python 3.12 + Pillow (GIF assembly, via the existing `pipeline` uv env), GitHub Actions + Pages, npm.

**Sources:** ADR 0001 (`docs/architecture/decisions/0001-live-mascot-v1.md`) decisions 3, 4, 6 and the acceptance criteria; manifest §Core Wedge (templates-first launch); brief acceptance criterion "fresh Vite + React app to a reacting mascot in ≤ 5 minutes"; roadmap row 4.

**Branch:** `feat/launch`, cut from `chore/rename-plushee` (which already holds Plans 1–3 and the rename).

## Deviations from the ADR (recorded here, logged in Task 14)
- **Hero GIF captured locally, not on Actions.** The ADR moved capture to Actions because the laptop's ffmpeg is 0-byte. Frames come from headless Chrome (proven on this laptop in Plan 3 with SwiftShader) and are assembled with Pillow, so no ffmpeg is needed and the GIF can be reviewed before anything is pushed. The capture script also runs on Actions unchanged if ever needed.
- **Paths follow the rename:** `skills/plushee/`, `packages/plushee/`, CLI `plushee`, contract key `extras.plushee`.

## Facts the executor needs
- `Mascot` props (`packages/plushee/src/react/mascot.tsx`): `name`, `src`, `basePath` (default `/mascots`), `state` (`idle|loading|error|success`, default `idle`), `material` (`plush|vinyl`, default `plush`), `palette` (`{ a, b }` hex), `lookAt` (`cursor|none`, default `cursor`), `width`/`height` (default 240), `className`, `style`, `aria-label`, `onReady(engine)`, `fallback`.
- `success` holds the happy face after one hop (design D3). The app decides when to go back to `idle`.
- `MascotEngine` (`packages/plushee/src/render/engine.ts`): `new MascotEngine({ canvas, random? })`, `load(src): Promise<boolean>`, `precompile()`, `enter()`, `setState`, `setMaterial`, `setPalette`, `setPointer(x, y, active)`, `poke()`, `resize(w, h)`, `tick(dt)` (advances motion and renders), `dispose()`.
- Palette region a = body, b = second colour (belly, face, accents).
- Headless Chrome needs `--use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist` for WebGL on this laptop.
- The laptop has low RAM. Do not start background pollers. Run capture once per task, not in a loop.

## File structure
| Path | Responsibility |
|---|---|
| `packages/plushee/src/cli/index.ts` | add `list` command, `rankTemplates`, `fetchIndex`, shared source resolution |
| `packages/plushee/test/cli.test.ts` | tests for `list` |
| `packages/plushee/package.json`, `src/index.ts` | version 0.1.0, `templatesBase`, repo metadata, `size` script |
| `packages/plushee/test/meta.test.ts` | VERSION matches package.json; templatesBase shape |
| `packages/plushee/scripts/size.mjs` | gzip size of our code reachable from an entry |
| `packages/plushee/README.md` | short npm page |
| `skills/plushee/SKILL.md` | the agent skill |
| `scripts/test/skill.test.mjs` | node:test guards for the skill |
| `apps/gallery/*` | gallery page, stage page, capture script |
| `apps/gallery/public/thumbs/*.png` | 12 committed thumbnails (captured) |
| `scripts/make_gif.py` + `pipeline/tests/test_make_gif.py` | frames → looping GIF |
| `docs/hero.gif` | the hero GIF (captured) |
| `scripts/smoke-fresh-app.sh` | README quick start, automated |
| `.github/workflows/ci.yml`, `.github/workflows/pages.yml` | CI additions, Pages deploy |
| `README.md`, `docs/architecture/CODEBASE-ARCHITECTURE.md` | launch README; module map paths |

---

### Task 0: Branch

- [ ] **Step 1: Cut the branch**

```bash
cd D:/live-mascot-agent && git switch chore/rename-plushee && git switch -c feat/launch
```
Expected: `Switched to a new branch 'feat/launch'`.

---

### Task 1: CLI `list` (template index + deterministic ranking)

**Files:**
- Modify: `packages/plushee/src/cli/index.ts`
- Test: `packages/plushee/test/cli.test.ts`

- [ ] **Step 1: Write the failing tests** (append inside the existing `describe('cli', …)` block, and add the helper above it)

```ts
const INDEX = {
  version: 1,
  templates: [
    { name: 'otter', file: 'otter.glb', description: 'A playful otter. Friendly apps.', tags: ['otter', 'animal', 'playful'], palette: { a: '#8a5a3c', b: '#f3dcc0' }, bytes: 1, source: { seed: 1 } },
    { name: 'robot', file: 'robot.glb', description: 'A small robot. Developer tools.', tags: ['robot', 'tech'], palette: { a: '#6f8fb0', b: '#e8eef5' }, bytes: 1, source: { seed: 1 } },
  ],
};

async function withIndex(index: unknown = INDEX) {
  const { dir, templates } = await setup();
  await writeFile(join(templates, 'index.json'), JSON.stringify(index));
  return { dir, templates };
}
```

```ts
  test('list ranks templates by tag and description overlap', async () => {
    const { templates } = await withIndex();
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    expect(await run(['list', 'a', 'tech', 'robot', '--from', templates])).toBe(0);
    expect(String(log.mock.calls[0]![0])).toMatch(/^robot\b/);
  });
  test('list --json prints the ranked entries', async () => {
    const { templates } = await withIndex();
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    expect(await run(['list', 'friendly', '--json', '--from', templates])).toBe(0);
    const out = JSON.parse(String(log.mock.calls[0]![0])) as Array<{ name: string; palette: { a: string } }>;
    expect(out.map((t) => t.name)).toEqual(['otter', 'robot']);
    expect(out[0]!.palette.a).toBe('#8a5a3c');
  });
  test('list with no words keeps index order', async () => {
    const { templates } = await withIndex();
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    expect(await run(['list', '--from', templates])).toBe(0);
    expect(log.mock.calls.map((c) => String(c[0]).split(/\s+/)[0])).toEqual(['otter', 'robot']);
  });
  test('list reads index.json from a URL source', async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(INDEX), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    expect(await run(['list', '--from', 'https://example.test/t/'])).toBe(0);
    expect(fetchMock.mock.calls[0]![0]).toBe('https://example.test/t/index.json');
    expect(log).toHaveBeenCalled();
  });
  test('list rejects an index that is not version 1', async () => {
    const { templates } = await withIndex({ version: 2, templates: [] });
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['list', '--from', templates])).toBe(1);
    expect(String(err.mock.calls[0]![0])).toMatch(/version 1/);
  });
  test('list without a source explains what to do', async () => {
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['list'], { templatesBase: '' })).toBe(1);
    expect(String(err.mock.calls[0]![0])).toMatch(/--from/);
  });
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `pnpm --filter plushee exec vitest run test/cli.test.ts`
Expected: the six new `list` tests FAIL (usage printed, exit code 1 or wrong output); the existing tests pass.

- [ ] **Step 3: Implement**

In `packages/plushee/src/cli/index.ts`:

Replace `USAGE` with:
```ts
const USAGE = `usage:
  plushee list [words ...] [--json] [--from <dir|url>]
  plushee add <name> [--from <dir|url>] [--dest public/mascots] [--force]
  plushee validate <file.glb> [more.glb ...]
  plushee --help`;
```

Extend `Parsed` and `parseArgs` with a boolean `--json`:
```ts
interface Parsed { positionals: string[]; values: Record<string, string>; force: boolean; help: boolean; json: boolean }
```
In `parseArgs`, initialise `json: false` and add the branch `else if (a === '--json') out.json = true;` next to `--force`.

Add, after `fetchTemplate`:
```ts
export interface TemplateEntry {
  name: string;
  description: string;
  tags: string[];
  palette: { a: string; b: string };
}

const NO_SOURCE = 'No template source configured. Pass --from <dir|url> (a local templates folder or the release URL).';

async function fetchIndex(from: string): Promise<TemplateEntry[]> {
  let text: string;
  if (/^https?:\/\//.test(from)) {
    const res = await fetch(`${from.replace(/\/$/, '')}/index.json`, { signal: AbortSignal.timeout(30_000) });
    if (!res.ok) throw new Error(`download failed: ${res.status} ${res.statusText}`);
    text = await res.text();
  } else {
    text = await readFile(join(from, 'index.json'), 'utf8');
  }
  const idx = JSON.parse(text) as { version?: unknown; templates?: unknown };
  if (idx.version !== 1 || !Array.isArray(idx.templates)) throw new Error('index.json is not a version 1 template index');
  return idx.templates as TemplateEntry[];
}

const words = (s: string) => s.toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length > 1);

/** The ADR's deterministic fallback for people without an agent: a name or tag hit scores 2, a description word 1. Ties keep index order. */
export function rankTemplates(templates: TemplateEntry[], query: string): TemplateEntry[] {
  const q = new Set(words(query));
  if (q.size === 0) return templates;
  const score = (t: TemplateEntry) => {
    const desc = new Set(words(t.description));
    let s = 0;
    for (const w of q) {
      if (t.name === w || t.tags.includes(w)) s += 2;
      else if (desc.has(w)) s += 1;
    }
    return s;
  };
  return templates
    .map((t, i) => ({ t, i, s: score(t) }))
    .sort((x, y) => y.s - x.s || x.i - y.i)
    .map((x) => x.t);
}

async function list(args: string[], cfg: Config): Promise<number> {
  const parsed = parseArgs(args);
  if (typeof parsed === 'string') { console.error(`${parsed}\n${USAGE}`); return 1; }
  if (parsed.help) { console.log(USAGE); return 0; }
  const from = parsed.values['--from'] ?? cfg.templatesBase;
  if (!from) { console.error(NO_SOURCE); return 1; }
  let templates: TemplateEntry[];
  try {
    templates = await fetchIndex(from);
  } catch (e) {
    console.error(`could not read the template index: ${describeError(e)}`);
    return 1;
  }
  const ranked = rankTemplates(templates, parsed.positionals.join(' '));
  if (parsed.json) {
    console.log(JSON.stringify(ranked.map(({ name, description, tags, palette }) => ({ name, description, tags, palette })), null, 2));
  } else {
    for (const t of ranked) console.log(`${t.name.padEnd(10)} ${t.palette.a} ${t.palette.b}  ${t.description}`);
  }
  return 0;
}
```

In `add`, replace the inline "No template source configured" string with `NO_SOURCE` (same text, so the existing test still passes).

In `run`, add `if (cmd === 'list') return list(rest, config);` before the `add` line.

- [ ] **Step 4: Run the tests**

Run: `pnpm --filter plushee exec vitest run test/cli.test.ts && pnpm --filter plushee typecheck`
Expected: all cli tests PASS; typecheck clean.

- [ ] **Step 5: Try it on the real index**

Run: `pnpm --filter plushee build && node packages/plushee/bin/plushee.mjs list penguin cold --from templates`
Expected: first line starts with `penguin`.

- [ ] **Step 6: Commit**

```bash
git add packages/plushee/src/cli/index.ts packages/plushee/test/cli.test.ts
git commit -m "feat(cli): plushee list ranks templates from index.json"
```

---

### Task 2: Publish metadata, bundle-size script, npm README

**Files:**
- Modify: `packages/plushee/package.json`, `packages/plushee/src/index.ts`
- Create: `packages/plushee/test/meta.test.ts`, `packages/plushee/scripts/size.mjs`, `packages/plushee/README.md`

- [ ] **Step 1: Write the failing test** `packages/plushee/test/meta.test.ts`

```ts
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
```

- [ ] **Step 2: Run it to see it fail**

Run: `pnpm --filter plushee exec vitest run test/meta.test.ts`
Expected: the templatesBase and repository tests FAIL (empty `templatesBase`, no `repository`).

- [ ] **Step 3: Update `packages/plushee/package.json`**

Set these fields (keep everything else):
```json
  "version": "0.1.0",
  "description": "Cute 3D mascots that react to your app: loading, error, success, your cursor. All motion in code.",
  "keywords": ["mascot", "3d", "threejs", "three", "react", "animation", "glb", "character"],
  "homepage": "https://kanwarkelide.github.io/plushee/",
  "repository": { "type": "git", "url": "git+https://github.com/KanwarKelide/plushee.git", "directory": "packages/plushee" },
  "bugs": "https://github.com/KanwarKelide/plushee/issues",
  "engines": { "node": ">=18.17" },
  "plushee": { "templatesBase": "https://github.com/KanwarKelide/plushee/releases/download/templates-v1" },
```
Add to `scripts`: `"size": "node scripts/size.mjs react.js && node scripts/size.mjs index.js"`.

In `packages/plushee/src/index.ts` set `export const VERSION = '0.1.0';`.

- [ ] **Step 4: Create `packages/plushee/scripts/size.mjs`**

```js
// Gzip size of our own code reachable from a dist entry (static and dynamic relative imports).
// Peer dependencies (three, react) and @gltf-transform/core are bare imports, so they are not counted.
import { readFileSync } from 'node:fs';
import { gzipSync } from 'node:zlib';

const dist = new URL('../dist/', import.meta.url);
const entry = process.argv[2] ?? 'react.js';
const seen = new Set();
function walk(file) {
  if (seen.has(file)) return;
  seen.add(file);
  const src = readFileSync(new URL(file, dist), 'utf8');
  for (const m of src.matchAll(/(?:from|import)\s*\(?\s*["']\.\/([^"']+)["']/g)) walk(m[1]);
}
walk(entry);
let raw = 0;
let gz = 0;
for (const f of seen) {
  const b = readFileSync(new URL(f, dist));
  raw += b.length;
  gz += gzipSync(b).length;
}
console.log(`${entry}: ${seen.size} files, ${(raw / 1024).toFixed(1)} KB raw, ${(gz / 1024).toFixed(1)} KB gzip (peer deps excluded)`);
```

- [ ] **Step 5: Run tests and the size script**

Run: `pnpm --filter plushee exec vitest run test/meta.test.ts && pnpm --filter plushee build && pnpm --filter plushee size`
Expected: 3 tests PASS; two lines like `react.js: N files, … KB gzip`. **Write down the `react.js` gzip number**: Task 8 puts it in the README.

- [ ] **Step 6: Create `packages/plushee/README.md`**

````markdown
# plushee

Cute 3D mascots that react to your app: loading, error, success, your cursor. All motion is code. Free, MIT, no API key.

```bash
npm i plushee three
npx plushee add otter        # copies otter.glb into public/mascots/
```

```tsx
import { Mascot } from 'plushee/react';

<Mascot name="otter" state={isLoading ? 'loading' : error ? 'error' : 'idle'} />
```

`npx plushee list` shows the 12 templates. Gallery, docs and the agent skill: https://github.com/KanwarKelide/plushee
````

- [ ] **Step 7: Check the tarball**

Run: `cd packages/plushee && pnpm pack --pack-destination ../../.pack && tar -tzf ../../.pack/plushee-0.1.0.tgz | sort && cd ../.. && rm -rf .pack`
Expected: `package/README.md`, `package/package.json`, `package/bin/plushee.mjs`, `package/dist/...`; no `.glb`, no `scripts/`, no `test/`.

- [ ] **Step 8: Full package suite, then commit**

Run: `pnpm --filter plushee test && pnpm --filter plushee typecheck`
Expected: all pass (137 + 3 new + Task 1's 6).

```bash
git add packages/plushee/package.json packages/plushee/src/index.ts packages/plushee/test/meta.test.ts packages/plushee/scripts/size.mjs packages/plushee/README.md
git commit -m "chore(package): 0.1.0 metadata, templates release URL, size script, npm README"
```

---

### Task 3: The agent skill

**Files:**
- Create: `skills/plushee/SKILL.md`, `scripts/test/skill.test.mjs`

- [ ] **Step 1: Write the failing guard test** `scripts/test/skill.test.mjs`

```js
// Guards from ADR 0001: the skill picks via index.json inside the user's agent, calls no API of ours,
// and ships no ip-as-logo files. Run: node --test scripts/test/*.test.mjs
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import assert from 'node:assert/strict';

const dir = new URL('../../skills/plushee/', import.meta.url);
// Windows checkouts may have CRLF line endings.
const read = () => readFileSync(new URL('SKILL.md', dir), 'utf8').replace(/
/g, '
');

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
```

- [ ] **Step 2: Run it to see it fail**

Run: `node --test scripts/test/*.test.mjs`
Expected: FAIL (`skills/plushee` does not exist).

- [ ] **Step 3: Write `skills/plushee/SKILL.md`**

````markdown
---
name: plushee
description: Add a cute 3D mascot to a React app that reacts to the app's loading, error and success states and follows the cursor. Use when the user asks for a mascot, a character, a buddy or a friendly animated helper in their web app.
---

# plushee: add a reacting 3D mascot

You add one mascot to the user's React app, recoloured if they asked, and wire it to state the app already has. All of this runs on the user's machine. There is no API to call and no key to ask for.

## 1. Check the project
- Read `package.json`. plushee needs `react` 18 or newer. If the app is not React, say: "plushee ships a React component only for now", and stop.
- Find the package manager from the lockfile: `pnpm-lock.yaml` → pnpm, `yarn.lock` → yarn, `bun.lockb` or `bun.lock` → bun, otherwise npm.
- Find the static folder that serves files from the site root: `public/` for Vite, Next.js and Create React App. If it is somewhere else, remember it for step 4.

## 2. Install
```bash
<pm> add plushee three          # npm: npm install plushee three
<pm> add -D @types/three        # only if the project uses TypeScript
```

## 3. Pick a template
Run:
```bash
npx plushee list --json
```
It prints every template with `name`, `description`, `tags` and default `palette` (`a` is the body colour, `b` the second colour: belly, face, accents). Add the user's own words after `list` to rank them, for example `npx plushee list cozy coffee app --json`.

Choose the closest template yourself from the descriptions and tags. Tell the user which one in one line and why. If nothing is close, say so, pick the nearest, and offer a recolour. Custom generation from a prompt is not available yet; do not promise it and do not try to generate a model.

## 4. Copy it into the project
```bash
npx plushee add <name>                          # writes public/mascots/<name>.glb
npx plushee add <name> --dest <static>/mascots  # when the static folder is not public/
```
Copy only the template you chose. Never edit the `.glb`.

## 5. Recolour (only if asked)
Map the user's colours to hex values: `a` for the body, `b` for the second colour. Keep `b` clearly lighter or darker than `a`, or the face and belly disappear. Pass them as a prop; the file stays the same:
```tsx
<Mascot name="otter" palette={{ a: '#2f6f5e', b: '#f4efe6' }} state={state} />
```

## 6. Wire it to real state
Find where the app already knows it is busy, failed or done: a `fetch` in a handler, React Query or SWR (`isPending`/`isLoading`, `isError`, `isSuccess`), a form submit, a server action's pending state. Map that to `state`:

| App moment | `state` |
|---|---|
| nothing happening | `'idle'` |
| request in flight | `'loading'` |
| request failed | `'error'` |
| request succeeded | `'success'`, then back to `'idle'` after about 2 seconds |

```tsx
import { useEffect, useState } from 'react';
import { Mascot } from 'plushee/react';

type MascotState = 'idle' | 'loading' | 'error' | 'success';

export function SaveButton() {
  const [state, setState] = useState<MascotState>('idle');
  useEffect(() => {
    if (state !== 'success') return;
    const id = setTimeout(() => setState('idle'), 2000);
    return () => clearTimeout(id);
  }, [state]);
  async function save() {
    setState('loading');
    try {
      const res = await fetch('/api/save', { method: 'POST' });
      setState(res.ok ? 'success' : 'error');
    } catch {
      setState('error');
    }
  }
  return (
    <div>
      <Mascot name="otter" state={state} width={200} height={200} aria-label="Otter mascot" />
      <button onClick={save}>Save</button>
    </div>
  );
}
```
Use the app's existing state. Do not add a new request or a fake delay just to show the mascot.

Next.js App Router: `plushee/react` is already a client component. Put the state wiring in a file that starts with `'use client'`, and render it from a server component as usual.

## 7. Check and hand over
- Run the project's typecheck or build. Fix what you broke.
- Tell the user where the mascot is and how to see each state (which action triggers loading, error, success).
- Mention the props they may want: `material="vinyl"` for a glossy toy look, `lookAt="none"` to stop following the cursor, `width`/`height`, `fallback` for an image when WebGL is unavailable.

## Facts to rely on
- States: `'idle'`, `'loading'`, `'error'`, `'success'`. Hover, click and cursor-following are built in.
- Reduced motion is respected automatically.
- Each mascot is one same-origin `.glb` under 1 MB. The npm package has no templates inside and makes no network calls at runtime.
- `basePath` (default `/mascots`) changes where `name` is looked up; `src` takes a full URL instead of `name`.
- Docs and gallery: https://github.com/KanwarKelide/plushee
````

- [ ] **Step 4: Run the guard test**

Run: `node --test scripts/test/*.test.mjs`
Expected: 5 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add skills/plushee/SKILL.md scripts/test/skill.test.mjs
git commit -m "feat(skill): plushee agent skill (pick via index.json, add, recolour, wire state)"
```

---

### Task 4: Gallery app (page)

**Files:**
- Create: `apps/gallery/package.json`, `apps/gallery/tsconfig.json`, `apps/gallery/vite.config.ts`, `apps/gallery/index.html`, `apps/gallery/scripts/copy-mascots.mjs`, `apps/gallery/src/main.tsx`, `apps/gallery/src/App.tsx`, `apps/gallery/src/templates.ts`, `apps/gallery/src/snippet.ts`, `apps/gallery/src/styles.css`, `apps/gallery/test/snippet.test.ts`
- Modify: `.gitignore`

Design decisions (one live mascot = one WebGL context; thumbnails are PNGs):
- Warm cream page `#fbf6ef`, ink `#2b1e1a`, system font stack (no web-font fetch). The accent is the selected template's palette `a`.
- Order top to bottom: name + one-line pitch + GitHub/npm links; stage (live mascot, state buttons, "move your cursor, click it"); controls (plush/vinyl, two colour inputs with reset); template strip (12 thumbnails); copyable snippet; footer (how templates were made, licences).
- On first load the stage cycles idle → loading → error → success every 2 s until the visitor touches any control (the page demos itself).
- Every button has a visible label; the selected template and state use `aria-pressed`.

- [ ] **Step 1: Scaffold `apps/gallery/package.json`**

```json
{
  "name": "gallery",
  "private": true,
  "type": "module",
  "scripts": {
    "mascots": "node scripts/copy-mascots.mjs",
    "predev": "pnpm --filter plushee build && pnpm run mascots",
    "dev": "vite",
    "prebuild": "pnpm --filter plushee build && pnpm run mascots",
    "build": "vite build",
    "pretypecheck": "pnpm --filter plushee build",
    "typecheck": "tsc --noEmit",
    "test": "vitest run",
    "capture": "pnpm run build && node scripts/capture.mjs"
  },
  "dependencies": { "plushee": "workspace:*", "react": "^19.0.0", "react-dom": "^19.0.0", "three": "^0.187.0" },
  "devDependencies": {
    "@types/react": "^19.0.0",
    "@types/react-dom": "^19.0.0",
    "@types/three": "^0.187.0",
    "@vitejs/plugin-react": "^4.3.0",
    "playwright-core": "^1.66.0",
    "typescript": "^5.7.0",
    "vite": "^6.0.0",
    "vitest": "^2.1.0"
  }
}
```

`apps/gallery/tsconfig.json`:
```json
{
  "extends": "../../tsconfig.base.json",
  "compilerOptions": { "noEmit": true, "declaration": false, "resolveJsonModule": true },
  "include": ["src", "test"]
}
```

`apps/gallery/vite.config.ts`:
```ts
import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// base './': the same build works at kanwarkelide.github.io/plushee/ and under vite preview.
export default defineConfig({
  base: './',
  plugins: [react()],
  build: {
    rollupOptions: {
      input: {
        main: fileURLToPath(new URL('index.html', import.meta.url)),
        stage: fileURLToPath(new URL('stage.html', import.meta.url)),
      },
    },
  },
});
```
(`stage.html` is created in Task 5. Until then, comment out the `stage` input line; Task 5 Step 1 restores it.)

`apps/gallery/scripts/copy-mascots.mjs`:
```js
import { copyFileSync, mkdirSync, readdirSync } from 'node:fs';

const src = new URL('../../../templates/', import.meta.url);
const dest = new URL('../public/mascots/', import.meta.url);
mkdirSync(dest, { recursive: true });
for (const f of readdirSync(src).filter((f) => f.endsWith('.glb'))) copyFileSync(new URL(f, src), new URL(f, dest));
```

`apps/gallery/index.html`:
```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <link rel="icon" href="data:," />
    <title>plushee: 3D mascots that react to your app</title>
    <meta name="description" content="Cute 3D mascots for React that react to loading, error, success and your cursor. All motion in code. Free, MIT, no API key." />
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

Add to `.gitignore`:
```
apps/gallery/public/mascots/
hero-frames/
```

Run: `pnpm install`
Expected: lockfile gains the `apps/gallery` importer; no errors.

- [ ] **Step 2: Write the failing snippet test** `apps/gallery/test/snippet.test.ts`

```ts
import { expect, test } from 'vitest';
import { snippet } from '../src/snippet';

test('default template: add command and the minimal component', () => {
  expect(snippet('otter', null, 'plush')).toBe(
    ['npx plushee add otter', '', "import { Mascot } from 'plushee/react';", '', '<Mascot name="otter" state={state} />'].join('\n'),
  );
});

test('recolour and vinyl show up as props', () => {
  const s = snippet('robot', { a: '#112233', b: '#ddeeff' }, 'vinyl');
  expect(s).toContain(`<Mascot name="robot" state={state} material="vinyl" palette={{ a: '#112233', b: '#ddeeff' }} />`);
});
```

Run: `pnpm --filter gallery test`
Expected: FAIL (cannot resolve `../src/snippet`).

- [ ] **Step 3: Implement `src/snippet.ts` and `src/templates.ts`**

`apps/gallery/src/snippet.ts`:
```ts
import type { Palette, PresetName } from 'plushee';

/** What the visitor copies: the CLI line and the component with only the props they changed. */
export function snippet(name: string, palette: Palette | null, material: PresetName): string {
  const props = [`name="${name}"`, 'state={state}'];
  if (material !== 'plush') props.push(`material="${material}"`);
  if (palette) props.push(`palette={{ a: '${palette.a}', b: '${palette.b}' }}`);
  return [`npx plushee add ${name}`, '', "import { Mascot } from 'plushee/react';", '', `<Mascot ${props.join(' ')} />`].join('\n');
}
```

`apps/gallery/src/templates.ts`:
```ts
import index from '../../../templates/index.json';
import type { Palette } from 'plushee';

export interface Template { name: string; description: string; palette: Palette }

export const TEMPLATES: Template[] = index.templates.map(({ name, description, palette }) => ({ name, description, palette }));
```

Run: `pnpm --filter gallery test`
Expected: 2 tests PASS.

- [ ] **Step 4: Write the page**

`apps/gallery/src/main.tsx`:
```tsx
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import './styles.css';

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);
```

`apps/gallery/src/App.tsx`:
```tsx
import { type CSSProperties, useEffect, useState } from 'react';
import { Mascot } from 'plushee/react';
import type { MascotState, Palette, PresetName } from 'plushee';
import { snippet } from './snippet';
import { TEMPLATES } from './templates';

const STATES: MascotState[] = ['idle', 'loading', 'error', 'success'];
const REPO = 'https://github.com/KanwarKelide/plushee';

export function App() {
  const [name, setName] = useState(TEMPLATES[0]!.name);
  const [state, setState] = useState<MascotState>('idle');
  const [material, setMaterial] = useState<PresetName>('plush');
  const [palette, setPalette] = useState<Palette | null>(null);
  const [touched, setTouched] = useState(false);
  const [copied, setCopied] = useState(false);
  const tpl = TEMPLATES.find((t) => t.name === name)!;
  const shown = palette ?? tpl.palette;

  // The page demos itself until the visitor touches a control.
  useEffect(() => {
    if (touched) return;
    let i = 0;
    const id = setInterval(() => setState(STATES[++i % STATES.length]!), 2000);
    return () => clearInterval(id);
  }, [touched]);

  const touch = () => setTouched(true);
  const code = snippet(name, palette, material);

  return (
    <main style={{ '--accent': tpl.palette.a } as CSSProperties}>
      <header>
        <h1>plushee</h1>
        <p>Cute 3D mascots that react to your app: loading, error, success, your cursor. All motion is code. Free, MIT, no API key.</p>
        <nav>
          <a href={REPO}>GitHub</a>
          <a href="https://www.npmjs.com/package/plushee">npm</a>
        </nav>
      </header>

      <section className="stage" aria-label="Live mascot">
        <Mascot name={name} basePath="./mascots" state={state} material={material} palette={palette ?? undefined} width={360} height={360} aria-label={`${name} mascot, ${state}`} />
        <div className="row" role="group" aria-label="State">
          {STATES.map((s) => (
            <button key={s} aria-pressed={state === s} onClick={() => { touch(); setState(s); }}>{s}</button>
          ))}
        </div>
        <p className="hint">Move your cursor. Click the mascot.</p>
      </section>

      <section className="controls" aria-label="Look">
        <div className="row" role="group" aria-label="Material">
          {(['plush', 'vinyl'] as const).map((m) => (
            <button key={m} aria-pressed={material === m} onClick={() => { touch(); setMaterial(m); }}>{m}</button>
          ))}
        </div>
        <label>Body <input type="color" value={shown.a} onChange={(e) => { touch(); setPalette({ ...shown, a: e.target.value }); }} /></label>
        <label>Second colour <input type="color" value={shown.b} onChange={(e) => { touch(); setPalette({ ...shown, b: e.target.value }); }} /></label>
        <button disabled={!palette} onClick={() => setPalette(null)}>Reset colours</button>
      </section>

      <section aria-label="Templates">
        <ul className="strip">
          {TEMPLATES.map((t) => (
            <li key={t.name}>
              <button aria-pressed={t.name === name} title={t.description} onClick={() => { touch(); setName(t.name); setPalette(null); }}>
                <img src={`./thumbs/${t.name}.png`} alt="" width={96} height={96} loading="lazy" />
                <span>{t.name}</span>
              </button>
            </li>
          ))}
        </ul>
        <p className="desc">{tpl.description}</p>
      </section>

      <section className="code" aria-label="Use it">
        <pre><code>{code}</code></pre>
        <button onClick={() => { void navigator.clipboard.writeText(code).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); }); }}>
          {copied ? 'Copied' : 'Copy'}
        </button>
        <p>Using an AI coding agent? <code>npx skills add KanwarKelide/plushee</code>, then ask it for a mascot.</p>
      </section>

      <footer>
        <p>The 12 templates were generated with FLUX.2 klein and TripoSG on free Kaggle GPUs, then hand-picked. Motion, face and materials are code in the npm package. <a href={`${REPO}/blob/main/LICENSES.md`}>Licences</a>.</p>
      </footer>
    </main>
  );
}
```

`apps/gallery/src/styles.css`:
```css
:root { color-scheme: light; --ink: #2b1e1a; --bg: #fbf6ef; --line: #e8dccd; font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; color: var(--ink); background: var(--bg); }
* { box-sizing: border-box; }
body { margin: 0; }
main { max-width: 880px; margin: 0 auto; padding: 32px 20px 64px; display: grid; gap: 28px; }
header h1 { font-size: 40px; margin: 0 0 8px; letter-spacing: -0.02em; }
header p { margin: 0 0 12px; font-size: 18px; line-height: 1.45; max-width: 60ch; }
nav { display: flex; gap: 16px; }
a { color: var(--ink); text-underline-offset: 3px; }
.stage { display: grid; justify-items: center; gap: 12px; padding: 16px; border: 1px solid var(--line); border-radius: 20px; background: #fff; }
.row { display: flex; gap: 8px; flex-wrap: wrap; justify-content: center; }
button { font: inherit; padding: 8px 14px; border-radius: 999px; border: 1px solid var(--line); background: #fff; color: var(--ink); cursor: pointer; }
button[aria-pressed="true"] { border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); }
button:disabled { opacity: 0.5; cursor: default; }
button:focus-visible, input:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
.hint { margin: 0; font-size: 14px; opacity: 0.75; }
.controls { display: flex; gap: 16px; flex-wrap: wrap; align-items: center; justify-content: center; }
.controls label { display: flex; gap: 8px; align-items: center; }
.strip { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(104px, 1fr)); gap: 10px; }
.strip button { width: 100%; display: grid; justify-items: center; gap: 4px; border-radius: 16px; padding: 8px; }
.strip img { width: 80px; height: 80px; object-fit: contain; }
.desc { margin: 12px 0 0; text-align: center; }
.code { position: relative; }
.code pre { margin: 0; padding: 16px; border-radius: 14px; background: #2b1e1a; color: #fbf6ef; overflow-x: auto; font-size: 14px; line-height: 1.5; }
.code > button { position: absolute; top: 10px; right: 10px; }
footer { font-size: 14px; opacity: 0.8; line-height: 1.5; }
@media (prefers-reduced-motion: reduce) { * { scroll-behavior: auto; } }
```

- [ ] **Step 5: Build, typecheck, look at it**

Run: `pnpm --filter gallery typecheck && pnpm --filter gallery build`
Expected: both clean; `apps/gallery/dist/index.html` and `apps/gallery/dist/mascots/*.glb` exist. Thumbnails are missing until Task 5 (broken images are expected now).

Screenshot the page with headless Chrome (pattern from Plan 3's `tpl.js`, SwiftShader flags above) via `pnpm --filter gallery exec vite preview --port 4173` and look at it: the mascot renders, the state cycle runs, the controls change the mascot. Stop the preview server afterwards.

- [ ] **Step 6: Commit**

```bash
git add apps/gallery .gitignore pnpm-lock.yaml
git commit -m "feat(gallery): static gallery page with live mascot, controls and copyable snippet"
```

---

### Task 5: Stage page and capture (thumbnails + hero frames)

**Files:**
- Create: `apps/gallery/stage.html`, `apps/gallery/src/stage.ts`, `apps/gallery/scripts/capture.mjs`
- Modify: `apps/gallery/vite.config.ts` (restore the `stage` input)
- Output (committed): `apps/gallery/public/thumbs/*.png`

- [ ] **Step 1: Restore the `stage` input** in `apps/gallery/vite.config.ts` (uncomment the line from Task 4).

- [ ] **Step 2: Create `apps/gallery/stage.html`**

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <link rel="icon" href="data:," />
    <title>plushee stage</title>
    <style>
      html, body { margin: 0; background: #fbf6ef; overflow: hidden; }
      #row { display: flex; }
      canvas { display: block; }
    </style>
  </head>
  <body>
    <div id="row"></div>
    <script type="module" src="/src/stage.ts"></script>
  </body>
</html>
```

- [ ] **Step 3: Create `apps/gallery/src/stage.ts`**

```ts
// Capture page, not linked from the gallery. Drives MascotEngine frame by frame (no rAF loop), so a
// slow software renderer still produces an evenly timed animation. Query: ?names=a,b,c&size=320
import { MascotEngine, type MascotState } from 'plushee';

const q = new URLSearchParams(location.search);
const names = (q.get('names') ?? 'blob').split(',');
const size = Number(q.get('size') ?? 320);
// Thumbnails: transparent page so the PNG sits on any background.
if (q.get('bg') === 'none') {
  document.documentElement.style.background = 'transparent';
  document.body.style.background = 'transparent';
}

/** One loop of the hero: idle (cursor sweep) → loading → error → success → idle. Seconds. */
export const LOOP_SECONDS = 8;
const TIMELINE: Array<[number, MascotState]> = [[0, 'idle'], [1.6, 'loading'], [4, 'error'], [5.6, 'success'], [7.6, 'idle']];

function stateAt(s: number): MascotState {
  let cur: MascotState = 'idle';
  for (const [at, st] of TIMELINE) if (s >= at) cur = st;
  return cur;
}

/** mulberry32: seeded, so blinks land on the same frames on every capture. */
function seeded(seed: number) {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const row = document.getElementById('row')!;
const engines = names.map((n, i) => {
  const canvas = document.createElement('canvas');
  canvas.style.width = `${size}px`;
  canvas.style.height = `${size}px`;
  row.append(canvas);
  const e = new MascotEngine({ canvas, random: seeded(i + 1) });
  e.resize(size, size);
  return { e, src: `./mascots/${n}.glb` };
});

let t = 0;
async function ready() {
  const ok = await Promise.all(engines.map(({ e, src }) => e.load(src)));
  if (ok.some((x) => !x)) throw new Error(`a mascot failed to load: ${names.join(',')}`);
  await Promise.all(engines.map(({ e }) => e.precompile()));
  engines.forEach(({ e }) => e.enter());
}

declare global {
  interface Window { stage: { ready: Promise<void>; step(dt: number, frames?: number): void; loopSeconds: number } }
}

window.stage = {
  ready: ready(),
  loopSeconds: LOOP_SECONDS,
  step(dt, frames = 1) {
    for (let k = 0; k < frames; k++) {
      t += dt;
      const s = stateAt(t % LOOP_SECONDS);
      for (const { e } of engines) {
        e.setState(s);
        if (s === 'idle') e.setPointer(0.8 * Math.sin(t * 1.3), 0.25, true);
        else e.setPointer(0, 0, false);
        e.tick(dt);
      }
    }
  },
};
```

- [ ] **Step 4: Create `apps/gallery/scripts/capture.mjs`**

```js
// node scripts/capture.mjs [--thumbs] [--hero <framesDir>] [--names blob,otter,robot] [--size 320] [--fps 20]
// Needs a built gallery (pnpm run build). Uses system Chrome (CHROME_PATH overrides) with SwiftShader WebGL.
import { mkdirSync, readFileSync, rmSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';
import { preview } from 'vite';

const argv = process.argv.slice(2);
const flag = (f) => argv.includes(f);
const opt = (f, d) => { const i = argv.indexOf(f); return i >= 0 ? argv[i + 1] : d; };
const root = fileURLToPath(new URL('..', import.meta.url));
const index = JSON.parse(readFileSync(new URL('../../../templates/index.json', import.meta.url), 'utf8'));

const server = await preview({ root, preview: { port: 4173, strictPort: true } });
const browser = await chromium.launch({
  ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : { channel: 'chrome' }),
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
});

async function open(names, size, width, extra = '') {
  const page = await browser.newPage({ viewport: { width, height: size }, deviceScaleFactor: 1 });
  const problems = [];
  page.on('pageerror', (e) => problems.push(e.message));
  page.on('console', (m) => { if (m.type() === 'warning' || m.type() === 'error') problems.push(m.text()); });
  await page.goto(`http://localhost:4173/stage.html?names=${names.join(',')}&size=${size}${extra}`);
  await page.evaluate(() => window.stage.ready);
  return { page, problems };
}

try {
  if (flag('--thumbs')) {
    const out = fileURLToPath(new URL('../public/thumbs/', import.meta.url));
    mkdirSync(out, { recursive: true });
    for (const { name } of index.templates) {
      const { page, problems } = await open([name], 256, 256, '&bg=none');
      await page.evaluate(() => window.stage.step(1 / 30, 45)); // 1.5 s: entrance settled, idle pose
      await page.screenshot({ path: `${out}${name}.png`, omitBackground: true });
      if (problems.length) throw new Error(`${name}: ${problems.join(' | ')}`);
      await page.close();
      console.log(`thumb ${name}`);
    }
  }
  const heroDir = opt('--hero');
  if (heroDir) {
    const names = opt('--names', 'blob,otter,robot').split(',');
    const size = Number(opt('--size', '320'));
    const fps = Number(opt('--fps', '20'));
    rmSync(heroDir, { recursive: true, force: true });
    mkdirSync(heroDir, { recursive: true });
    const { page, problems } = await open(names, size, size * names.length);
    const loop = await page.evaluate(() => window.stage.loopSeconds);
    await page.evaluate(([dt, n]) => window.stage.step(dt, n), [1 / fps, fps * loop]); // warm-up loop: the capture starts where it ends
    const frames = fps * loop;
    for (let i = 0; i < frames; i++) {
      await page.evaluate((dt) => window.stage.step(dt), 1 / fps);
      await page.screenshot({ path: `${heroDir}/frame-${String(i).padStart(4, '0')}.png` });
    }
    if (problems.length) throw new Error(problems.join(' | '));
    console.log(`hero: ${frames} frames in ${heroDir}`);
  }
} finally {
  await browser.close();
  server.httpServer.close();
}
```
Thumbnails load the stage with `bg=none` and screenshot with `omitBackground: true`, so the PNGs are transparent; the hero keeps the cream page background.

- [ ] **Step 5: Capture thumbnails**

Run: `pnpm --filter gallery capture --thumbs`
Expected: 12 lines `thumb <name>`; `apps/gallery/public/thumbs/` holds 12 PNGs. Open three of them (bear, penguin, robot) and check: whole mascot in frame, face visible, transparent background. If a mascot is cropped, the engine's camera framing is the cause: report it, do not patch the engine in this task.

- [ ] **Step 6: Rebuild and look at the gallery with thumbnails** (same preview + screenshot as Task 4 Step 5). The strip shows 12 mascots.

- [ ] **Step 7: Commit**

```bash
git add apps/gallery/stage.html apps/gallery/src/stage.ts apps/gallery/scripts/capture.mjs apps/gallery/vite.config.ts apps/gallery/public/thumbs
git commit -m "feat(gallery): frame-stepped stage page and capture script; 12 thumbnails"
```

---

### Task 6: Hero GIF

**Files:**
- Create: `scripts/make_gif.py`, `pipeline/tests/test_make_gif.py`
- Output (committed): `docs/hero.gif`

- [ ] **Step 1: Write the failing test** `pipeline/tests/test_make_gif.py`

```python
import importlib.util
from pathlib import Path

import pytest
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "make_gif.py"


def _mod():
    spec = importlib.util.spec_from_file_location("make_gif", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_make_gif_writes_a_looping_animation(tmp_path):
    frames = []
    for i in range(6):
        p = tmp_path / f"frame-{i:04d}.png"
        Image.new("RGB", (40, 30), (40 * i, 120, 200 - 30 * i)).save(p)
        frames.append(p)
    out = tmp_path / "a.gif"
    size = _mod().make_gif(frames, out, fps=10)
    g = Image.open(out)
    assert size == out.stat().st_size
    assert g.n_frames == 6
    assert g.info["loop"] == 0
    assert g.info["duration"] == 100


def test_make_gif_refuses_no_frames(tmp_path):
    with pytest.raises(ValueError):
        _mod().make_gif([], tmp_path / "a.gif", fps=10)
```

Run: `cd pipeline && uv run pytest tests/test_make_gif.py -q`
Expected: FAIL (`scripts/make_gif.py` not found).

- [ ] **Step 2: Implement `scripts/make_gif.py`**

```python
"""Assemble PNG frames into a looping GIF. The dev laptop's ffmpeg is unusable, Pillow is already in the pipeline env.

uv run --project pipeline python scripts/make_gif.py hero-frames docs/hero.gif --fps 20 [--width 720] [--colours 128]
"""

import argparse
from pathlib import Path

from PIL import Image


def make_gif(frames: list[Path], out: Path, fps: int, width: int | None = None, colours: int = 128) -> int:
    if not frames:
        raise ValueError("no frames")
    imgs = [Image.open(f).convert("RGB") for f in frames]
    if width and imgs[0].width != width:
        h = round(imgs[0].height * width / imgs[0].width)
        imgs = [im.resize((width, h), Image.Resampling.LANCZOS) for im in imgs]
    # One palette from a strip of sampled frames: stable colours frame to frame, so no flicker.
    step = max(1, len(imgs) // 8)
    sample = imgs[::step]
    strip = Image.new("RGB", (imgs[0].width, imgs[0].height * len(sample)))
    for i, im in enumerate(sample):
        strip.paste(im, (0, i * im.height))
    pal = strip.quantize(colours, method=Image.Quantize.MEDIANCUT)
    q = [im.quantize(palette=pal, dither=Image.Dither.NONE) for im in imgs]
    out.parent.mkdir(parents=True, exist_ok=True)
    q[0].save(out, save_all=True, append_images=q[1:], duration=round(1000 / fps), loop=0, optimize=True, disposal=1)
    return out.stat().st_size


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("frames", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--fps", type=int, default=20)
    p.add_argument("--width", type=int)
    p.add_argument("--colours", type=int, default=128)
    a = p.parse_args()
    files = sorted(a.frames.glob("frame-*.png"))
    size = make_gif(files, a.out, a.fps, a.width, a.colours)
    print(f"{a.out}: {len(files)} frames, {size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
```

Run: `cd pipeline && uv run pytest tests/test_make_gif.py -q && uv run ruff check ../scripts`
Expected: 2 passed; ruff clean.

- [ ] **Step 3: Capture hero frames and assemble**

Run (from repo root):
```bash
pnpm --filter gallery capture --hero ../../hero-frames --names blob,otter,robot --size 320 --fps 20
uv run --project pipeline python scripts/make_gif.py hero-frames docs/hero.gif --fps 20
```
Expected: `hero: 160 frames …`, then `docs/hero.gif: 160 frames, X MB`.

Targets: ≤ 5 MB (GitHub renders larger GIFs slowly); aim for ≤ 3 MB. If over: first `--colours 96`, then `--fps 15` in both commands, then `--width 720`. Report the final size and settings.

- [ ] **Step 4: Review the GIF**

Open `docs/hero.gif` and check: three mascots, the idle cursor sweep, loading dots, error frown and shake, success hop and smile, back to idle; the loop seam is not jarring; no colour banding that makes the plush look broken. Send it to Kanwar (SendUserFile) with one line naming the trio and size, since the trio (blob, otter, robot) is a default he may want to swap.

- [ ] **Step 5: Commit**

```bash
git add scripts/make_gif.py pipeline/tests/test_make_gif.py docs/hero.gif
git commit -m "feat: hero GIF (frame-stepped capture, Pillow assembly)"
```

---

### Task 7: Fresh-app smoke test (the README quick start, automated)

**Files:**
- Create: `scripts/smoke-fresh-app.sh`

- [ ] **Step 1: Write the script**

```bash
#!/usr/bin/env bash
# A fresh Vite + React app, set up exactly as the README says, must build with a mascot in it.
#   scripts/smoke-fresh-app.sh          # plushee from a packed tarball, templates from ./templates
#   scripts/smoke-fresh-app.sh npm      # plushee from npm, templates from the release (after launch)
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
mode="${1:-tarball}"
work="$(mktemp -d)"
start=$(date +%s)

if [ "$mode" = tarball ]; then
  (cd "$repo/packages/plushee" && pnpm build >/dev/null && pnpm pack --pack-destination "$work" >/dev/null)
  spec="$(ls "$work"/plushee-*.tgz)"
  from=(--from "$repo/templates")
else
  spec="plushee"
  from=()
fi

cd "$work"
npx --yes create-vite@6 app --template react-ts >/dev/null
cd app
npm install --no-audit --no-fund >/dev/null
npm install --no-audit --no-fund "$spec" three >/dev/null
npm install --no-audit --no-fund -D @types/three >/dev/null
npx plushee add otter "${from[@]}"
cat > src/App.tsx <<'EOF'
import { useState } from 'react';
import { Mascot } from 'plushee/react';

export default function App() {
  const [state, setState] = useState<'idle' | 'loading' | 'error' | 'success'>('idle');
  return (
    <main>
      <Mascot name="otter" state={state} />
      <button onClick={() => setState('loading')}>load</button>
      <button onClick={() => setState('error')}>fail</button>
      <button onClick={() => setState('success')}>done</button>
    </main>
  );
}
EOF
npm run build >/dev/null
test -f public/mascots/otter.glb
test -d dist
echo "smoke ok ($mode) in $(( $(date +%s) - start )) s"
```

- [ ] **Step 2: Run it**

Run: `bash scripts/smoke-fresh-app.sh`
Expected: `smoke ok (tarball) in N s`. Record N; the README's "under 5 minutes" claim is about a person, this is the machine floor. If `create-vite@6` prompts, the script hangs: add `< /dev/null` to that line and re-run.

- [ ] **Step 3: Commit**

```bash
git add scripts/smoke-fresh-app.sh
git update-index --chmod=+x scripts/smoke-fresh-app.sh
git commit -m "test: fresh Vite app smoke test mirroring the README quick start"
```

---

### Task 8: README and architecture doc paths

**Files:**
- Modify: `README.md`, `docs/architecture/CODEBASE-ARCHITECTURE.md`

- [ ] **Step 1: Replace `README.md`** (put Task 2's measured gzip number where it says `<SIZE>`; it is a number from `pnpm --filter plushee size`, not an estimate)

````markdown
# plushee

![Three plushee mascots going idle, loading, error, success](docs/hero.gif)

Cute 3D mascots for React that react to your app: loading, error, success, your cursor. All motion is code: blinking, breathing, squash and stretch, looking at the pointer. Free, MIT, no API key.

**[Try the gallery](https://kanwarkelide.github.io/plushee/)**

## Quick start

With an AI coding agent (Claude Code, Codex, Cursor):

```bash
npx skills add KanwarKelide/plushee
```
Then ask: *"add a mascot that reacts when the form is saving, fails or succeeds"*. The agent picks a template, copies it into your project and wires it to the state you already have.

By hand:

```bash
npm i plushee three
npx plushee add otter        # copies otter.glb into public/mascots/
```

```tsx
import { useState } from 'react';
import { Mascot } from 'plushee/react';

export default function App() {
  const [state, setState] = useState<'idle' | 'loading' | 'error' | 'success'>('idle');
  return (
    <main>
      <Mascot name="otter" state={state} />
      <button onClick={() => setState('loading')}>load</button>
      <button onClick={() => setState('error')}>fail</button>
      <button onClick={() => setState('success')}>done</button>
    </main>
  );
}
```

## Templates

`npx plushee list` prints them with descriptions and default colours. Recolour any of them with `palette`.

<p>
<img src="apps/gallery/public/thumbs/bear.png" width="96" alt="bear">
<img src="apps/gallery/public/thumbs/blob.png" width="96" alt="blob">
<img src="apps/gallery/public/thumbs/bunny.png" width="96" alt="bunny">
<img src="apps/gallery/public/thumbs/cat.png" width="96" alt="cat">
<img src="apps/gallery/public/thumbs/chick.png" width="96" alt="chick">
<img src="apps/gallery/public/thumbs/cloud.png" width="96" alt="cloud">
<img src="apps/gallery/public/thumbs/dino.png" width="96" alt="dino">
<img src="apps/gallery/public/thumbs/frog.png" width="96" alt="frog">
<img src="apps/gallery/public/thumbs/ghost.png" width="96" alt="ghost">
<img src="apps/gallery/public/thumbs/otter.png" width="96" alt="otter">
<img src="apps/gallery/public/thumbs/penguin.png" width="96" alt="penguin">
<img src="apps/gallery/public/thumbs/robot.png" width="96" alt="robot">
</p>

## Props

| Prop | Default | |
|---|---|---|
| `name` | | template file name, loaded from `basePath` |
| `state` | `'idle'` | `'idle'`, `'loading'`, `'error'`, `'success'` (success holds until you change it) |
| `material` | `'plush'` | `'plush'` (soft fabric) or `'vinyl'` (glossy toy) |
| `palette` | template colours | `{ a: '#hex', b: '#hex' }`: `a` body, `b` belly, face and accents |
| `lookAt` | `'cursor'` | `'none'` stops following the pointer |
| `width`, `height` | `240` | number (px) or CSS length |
| `basePath` | `'/mascots'` | where `name` is looked up |
| `src` | | full URL to a `.glb` instead of `name` |
| `fallback` | | rendered when WebGL is unavailable |
| `aria-label`, `className`, `style` | | passed to the canvas |
| `onReady` | | receives the engine (advanced: `engine.poke()`, `engine.stats`) |

Hover and click reactions are built in. Reduced motion is respected: no hops or shakes.

## Size and runtime

- `plushee/react` adds about **<SIZE> KB gzip** of plushee code. `three` and `react` are peer dependencies you already have or install once.
- Each mascot is one `.glb` under 1 MB, served from your own site. The package makes no network calls at runtime and collects nothing.
- The renderer pauses when the mascot is off-screen or the tab is hidden, and releases its WebGL context on unmount.
- Works with Vite, Next.js (App Router: `plushee/react` is a client component) and any React 18+ app.

## How the templates were made

A prompt goes to FLUX.2 klein (image), TripoSG turns the image into a mesh, and a Python pipeline cleans it, finds the eyes, assigns two colour regions and writes a GLB that follows a small contract (`extras.plushee` on the `body` node). The 12 templates took about 73 minutes on free Kaggle T4 GPUs and were hand-picked from 33 candidates. Faces, motion and materials are not in the file: they are code in the package, so every mascot gets the same expressions.

Custom generation from your own prompt is planned. Until then, the skill picks the closest template and recolours it.

## Repo

| Path | What |
|---|---|
| `packages/plushee` | npm package: React component, engine, CLI (`list`, `add`, `validate`) |
| `skills/plushee` | the agent skill |
| `templates` | the 12 GLBs and `index.json` (also a GitHub release, `templates-v1`) |
| `apps/gallery` | the gallery page |
| `pipeline`, `notebooks/kaggle` | the generation pipeline |

Develop: `pnpm install && pnpm test`. Pipeline: `cd pipeline && uv run pytest`.

## Licence

MIT, including the templates. Model and dependency licences: [LICENSES.md](LICENSES.md).
````

Check every fact in it against the code before committing: prop defaults (`mascot.tsx`), "pauses off-screen" (IntersectionObserver + visibilityState in `mascot.tsx`), `forceContextLoss` on dispose (`engine.ts`), 73 GPU minutes and 33 candidates (hub decisions log, 2026-12-14). Remove any line you cannot back.

Add to `LICENSES.md`, after the models table: `Templates (templates/*.glb) are MIT, like the rest of the repo. They were generated with the models above; FLUX.2 klein (Apache-2.0) and TripoSG (MIT) place no restriction on outputs.`

- [ ] **Step 2: Update the module map** in `docs/architecture/CODEBASE-ARCHITECTURE.md`

Replace the rows `packages/live-mascot/` → `packages/plushee/` (CLI bin `add`, `list`, `validate`; `generate` later) and `skills/live-mascot/SKILL.md` → `skills/plushee/SKILL.md` (install `npx skills add KanwarKelide/plushee`); `apps/gallery/` row: "Static Vite gallery; `stage.html` + `scripts/capture.mjs` capture thumbnails and frames; `scripts/make_gif.py` makes the hero GIF (locally, Pillow)". Add a dated line under the doc's freshness header: `2026-12-14: renamed to plushee; gallery and skill paths updated (Plan 4).`

- [ ] **Step 3: Commit**

```bash
git add README.md LICENSES.md docs/architecture/CODEBASE-ARCHITECTURE.md
git commit -m "docs: launch README; template licence; architecture map follows the rename"
```

---

### Task 9: CI additions and Pages workflow

**Files:**
- Modify: `.github/workflows/ci.yml`
- Create: `.github/workflows/pages.yml`

- [ ] **Step 1: Extend `ci.yml`**

In the `runtime` job, after `pnpm -r test`, add:
```yaml
      - run: node --test scripts/test/*.test.mjs
```
(`pnpm -r test` now also runs the gallery's vitest; `pnpm -r typecheck` covers the gallery.)

Add jobs:
```yaml
  gallery:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
      - uses: actions/setup-node@v4
        with: { node-version: 22, cache: pnpm }
      - run: pnpm install --frozen-lockfile
      - run: pnpm --filter gallery build
      - name: every template has a thumbnail
        run: |
          for f in templates/*.glb; do n=$(basename "$f" .glb); test -f "apps/gallery/public/thumbs/$n.png" || { echo "missing thumb $n"; exit 1; }; done

  smoke:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
      - uses: actions/setup-node@v4
        with: { node-version: 22, cache: pnpm }
      - run: pnpm install --frozen-lockfile
      - run: bash scripts/smoke-fresh-app.sh
```

- [ ] **Step 2: Create `.github/workflows/pages.yml`**

```yaml
name: pages
on:
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read
  pages: write
  id-token: write

concurrency:
  group: pages
  cancel-in-progress: true

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
      - uses: actions/setup-node@v4
        with: { node-version: 22, cache: pnpm }
      - run: pnpm install --frozen-lockfile
      - run: pnpm --filter gallery build
      - uses: actions/upload-pages-artifact@v3
        with: { path: apps/gallery/dist }
  deploy:
    needs: build
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deploy.outputs.page_url }}
    steps:
      - id: deploy
        uses: actions/deploy-pages@v4
```

- [ ] **Step 3: Local equivalents of every CI step**

Run:
```bash
pnpm install --frozen-lockfile && pnpm -r typecheck && pnpm -r test && node --test scripts/test/*.test.mjs && pnpm --filter gallery build
cd pipeline && uv run ruff check . ../notebooks ../scripts && uv run pytest -q && cd ..
node packages/plushee/bin/plushee.mjs validate templates/*.glb && uv run --project pipeline live-mascot-pipeline check-templates templates
```
Expected: all green. Pipeline test count 122 (120 + 2).

- [ ] **Step 4: Commit**

```bash
git add .github/workflows/ci.yml .github/workflows/pages.yml
git commit -m "ci: skill guards, gallery build, fresh-app smoke; Pages deploy"
```

- [ ] **Step 5: Branch review before anything leaves the laptop**

Dispatch the final code reviewer over `chore/rename-plushee..feat/launch` (and the rename commit `90c84d4`). Fix what it finds, re-run Step 3. Then stop and report to Kanwar: the GIF, the gallery screenshot, test counts, the measured size. **Tasks 10–14 do not start without his go.**

---

## Launch (outward-facing: each task needs Kanwar's explicit go in the session)

Order matters: the release URL and Pages only work on a public repo (Pages on a private repo needs a paid plan; private release assets need auth), and the npm package's `templatesBase` points at that release.

### Task 10: Create the repo private and get CI green

> **Amended 2026-12-15 (branch review):** every local commit before `f4f8ebb`, including `main`'s bootstrap commit `ce8f18c`, holds private planning text (the employment constraint, hub paths) and the vendored ip-as-logo skill. A public repo would expose them through its history, PR pages and branches. So the old local history is never pushed. Kanwar picks one way to push before Step 2 runs. Recommended: GitHub's `main` starts as one fresh root commit holding the cleaned `feat/launch` tree, and the old history stays only on the laptop (tag `pre-public-history`). After that, work flows through PRs as usual. The step list below is the original. Read Step 2's "push all branches" and Step 5's "branches stay pushed" as superseded.


- [ ] **Step 1:** `gh repo create KanwarKelide/plushee --private --description "Cute 3D mascots for React that react to your app. All motion in code." --source . --remote origin`
- [ ] **Step 2:** `git push -u origin main && git push -u origin feat/launch` (and `feat/runtime`, `feat/pipeline-templates`, `chore/rename-plushee`, `feat/generation-spike` so their history exists on GitHub).
- [ ] **Step 3:** `gh pr create --base main --head feat/launch --title "plushee v0.1: runtime, pipeline, 12 templates, skill, gallery" --body-file <scratchpad file>`; the body states problem, approach, trade-offs, the hero GIF, and that it carries Plans 1–4 (PR body ends with the attribution lines from the session reminder).
- [ ] **Step 4:** Wait for CI with one blocking call (`gh pr checks <n> --watch --interval 60`), not a background poller. CI has never run on GitHub: expect fixes (pnpm/action-setup reading `packageManager`, the licence check's substring matching, Chrome-free jobs). Fix forward on `feat/launch`, one commit per fix.
- [ ] **Step 5:** Kanwar merges (his rule: squash). The branches stay pushed, so the per-task history remains readable.

### Task 11: Go public, release the templates, turn on Pages

- [ ] **Step 1:** `gh repo edit KanwarKelide/plushee --visibility public --accept-visibility-change-consequences --homepage https://kanwarkelide.github.io/plushee/ --add-topic mascot --add-topic threejs --add-topic react --add-topic 3d --add-topic claude-code-skill`
- [ ] **Step 2:** `gh release create templates-v1 templates/*.glb templates/index.json --target main --title "Templates v1" --notes "The 12 template mascots for plushee 0.1. Copy one into your app with npx plushee add <name>."`
- [ ] **Step 3:** Verify the URL the package uses: `node packages/plushee/bin/plushee.mjs list` (no `--from`: uses `templatesBase`). Expected: 12 lines.
- [ ] **Step 4:** `gh api -X POST repos/KanwarKelide/plushee/pages -f build_type=workflow`, then `gh workflow run pages.yml` and one blocking `gh run watch`. Open https://kanwarkelide.github.io/plushee/ in headless Chrome and screenshot it: mascot renders, thumbnails load.

### Task 12: npm publish (Kanwar runs it: his npm account and 2FA)

- [ ] **Step 1:** Kanwar: `! npm whoami` (log in with `! npm login` if needed).
- [ ] **Step 2:** Kanwar: `! cd packages/plushee && npm publish --access public` (`prepublishOnly` builds first).
- [ ] **Step 3:** `npm view plushee version` → `0.1.0`.

### Task 13: Post-launch checks

- [ ] **Step 1:** `bash scripts/smoke-fresh-app.sh npm` → `smoke ok (npm)`: npm package plus release templates, no local files.
- [ ] **Step 2:** In an empty temp folder, `npx skills add KanwarKelide/plushee --help` to learn its flags, then install the skill non-interactively and check `SKILL.md` landed where the agent reads skills. Report the exact command that worked; README's install line must match it.
- [ ] **Step 3:** If either fails, fix on a `fix/` branch and PR; do not republish npm for a docs-only fix.

### Task 14: Record

- [ ] **Step 1:** Roadmap row 4 → "Done", with the npm version, release tag and Pages URL; row 5 → "Ready to write" if the HF account question is answered, else unchanged.
- [ ] **Step 2:** Hub decisions log entry: launch date, URLs, GIF size and trio, measured bundle size, smoke timings, the two ADR deviations above, CI fixes made on first run.
- [ ] **Step 3:** Update the project memory (`live-mascot-agent-project.md`): public, URLs, next is Plan 5.
- [ ] **Step 4:** Launch posts are Kanwar's to write and post: hand him the GIF, the gallery URL and the facts above.
