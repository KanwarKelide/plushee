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
It prints every template with `name`, `category`, `description`, `tags` and default `palette` (`a` is the body colour, `b` the second colour: belly, face, accents). Add the user's own words after `list` to rank them, for example `npx plushee list cozy coffee app --json`. To see one group, add `--category` with `festivals`, `animals`, `objects`, `food`, `people` or `characters`.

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
