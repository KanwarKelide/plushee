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

`npx plushee list` shows the 37 templates by category. Gallery, docs and the agent skill: https://github.com/KanwarKelide/plushee
