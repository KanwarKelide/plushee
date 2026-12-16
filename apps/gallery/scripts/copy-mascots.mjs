import { copyFileSync, mkdirSync, readdirSync } from 'node:fs';

const src = new URL('../../../templates/', import.meta.url);
const dest = new URL('../public/mascots/', import.meta.url);
mkdirSync(dest, { recursive: true });
for (const f of readdirSync(src).filter((f) => f.endsWith('.glb'))) copyFileSync(new URL(f, src), new URL(f, dest));
