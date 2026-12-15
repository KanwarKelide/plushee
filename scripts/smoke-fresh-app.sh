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
npx --yes create-vite@6 app --template react-ts </dev/null >/dev/null
cd app
npm install --no-audit --no-fund >/dev/null
npm install --no-audit --no-fund "$spec" three >/dev/null
npm install --no-audit --no-fund -D @types/three >/dev/null
npx plushee add otter ${from[@]+"${from[@]}"}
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
npm run build | tail -n 8
test -f public/mascots/otter.glb
test -d dist
echo "smoke ok ($mode) in $(( $(date +%s) - start )) s"
cd "$repo"
rm -rf "$work"
