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
