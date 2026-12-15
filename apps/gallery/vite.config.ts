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
