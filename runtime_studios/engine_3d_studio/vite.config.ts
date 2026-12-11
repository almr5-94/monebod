import { defineConfig } from 'vite';
import { resolve } from 'node:path';

export default defineConfig({
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
  },
  optimizeDeps: {
    exclude: ['@babylonjs/havok'],
  },
  build: {
    target: 'esnext',
    rollupOptions: {
      input: {
        three: resolve(__dirname, 'index.html'),
        babylon: resolve(__dirname, 'babylon.html'),
      },
    },
  },
});
