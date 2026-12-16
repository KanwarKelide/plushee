import { readFileSync, writeFileSync } from 'node:fs';
import { defineConfig } from 'tsup';

// One config with code splitting: index.js and react.js import the engine from the same shared chunk,
// so there is one copy of the engine and its once-per-page texture caches per page.
export default defineConfig({
  entry: {
    index: 'src/index.ts',
    react: 'src/react/mascot.tsx',
    validate: 'src/validate/index.ts',
    cli: 'src/cli/index.ts',
  },
  format: ['esm'],
  splitting: true,
  dts: true,
  external: ['three', 'react', 'react/jsx-runtime', '@gltf-transform/core'],
  // "use client" on dist/react.js only (a global banner would mark the framework-free core too).
  async onSuccess() {
    const file = 'dist/react.js';
    const src = readFileSync(file, 'utf8');
    if (!src.startsWith('"use client"')) writeFileSync(file, `"use client";\n${src}`);
  },
});
