# plushee

[![npm](https://img.shields.io/npm/v/plushee?color=ff9466)](https://www.npmjs.com/package/plushee)
[![CI](https://github.com/KanwarKelide/plushee/actions/workflows/ci.yml/badge.svg)](https://github.com/KanwarKelide/plushee/actions/workflows/ci.yml)
[![gzip size](https://img.shields.io/badge/plushee%2Freact-11.1%20KB%20gzip-blue)](#size-and-runtime)
[![MIT licence](https://img.shields.io/badge/licence-MIT-green)](LICENSE)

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

For Christmas and New Year:

<p>
<img src="apps/gallery/public/thumbs/santa.png" width="96" alt="santa">
<img src="apps/gallery/public/thumbs/reindeer.png" width="96" alt="reindeer">
<img src="apps/gallery/public/thumbs/christmas-tree.png" width="96" alt="christmas-tree">
<img src="apps/gallery/public/thumbs/snowman.png" width="96" alt="snowman">
<img src="apps/gallery/public/thumbs/gingerbread.png" width="96" alt="gingerbread">
<img src="apps/gallery/public/thumbs/gift.png" width="96" alt="gift">
<img src="apps/gallery/public/thumbs/stocking.png" width="96" alt="stocking">
<img src="apps/gallery/public/thumbs/jingle-bell.png" width="96" alt="jingle-bell">
<img src="apps/gallery/public/thumbs/party-popper.png" width="96" alt="party-popper">
<img src="apps/gallery/public/thumbs/firework.png" width="96" alt="firework">
<img src="apps/gallery/public/thumbs/midnight-clock.png" width="96" alt="midnight-clock">
<img src="apps/gallery/public/thumbs/party-hat.png" width="96" alt="party-hat">
</p>

And all year round:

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

Hover and click reactions are built in. Reduced motion is respected: no entrance squash, error shake, hover wiggle or bouncing loading dots, and the success hop becomes a small nudge.

## Size and runtime

- `plushee/react` adds **11.1 KB gzip** (33.6 KB raw) of plushee code, measured with `pnpm --filter plushee size`. `three` and `react` are peer dependencies you already have or install once.
- Each mascot is one `.glb` under 1 MB, served from your own site. The package makes no network calls at runtime and collects nothing.
- The renderer pauses when the mascot is off-screen or the tab is hidden, and releases its WebGL context on unmount.
- Works with Vite, Next.js (App Router: `plushee/react` is a client component) and any React 18+ app.

## How the templates were made

A prompt goes to FLUX.2 klein (image), TripoSG turns the image into a mesh, and a Python pipeline cleans it, finds the eyes, assigns two colour regions and writes a GLB that follows a small contract (`extras.plushee` on the `body` node). The first 12 templates took about 73 minutes on free Kaggle T4 GPUs and were hand-picked from 33 candidates; the 13 added in 0.2.0 took about 132 minutes over two runs and were picked from 52; the 12 festive ones took about 164 minutes over three runs. Faces, motion and materials are not in the file: they are code in the package, so every mascot gets the same expressions.

Custom generation from your own prompt is planned. Until then, the skill picks the closest template and recolours it.

## Repo

| Path | What |
|---|---|
| `packages/plushee` | npm package: React component, engine, CLI (`list`, `add`, `validate`) |
| `skills/plushee` | the agent skill |
| `templates` | the 37 GLBs and `index.json` (also GitHub releases: `templates-v1` has 12, `templates-v2` has 25, `templates-v3` all 37) |
| `apps/gallery` | the gallery page |
| `pipeline`, `notebooks/kaggle` | the generation pipeline |

Develop: `pnpm install && pnpm test`. Pipeline: `cd pipeline && uv run pytest`.

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for setup and conventions, and the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately: [SECURITY.md](SECURITY.md). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Licence

MIT, including the templates. Model and dependency licences: [LICENSES.md](LICENSES.md).
