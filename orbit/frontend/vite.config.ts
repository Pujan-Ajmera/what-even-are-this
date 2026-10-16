import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Orbit's frontend dev server. The backend runs separately on port 8000.
// We ALSO proxy /api and /ws so the app works behind a single origin if needed.
const BACKEND = process.env.VITE_API_BASE ?? 'http://localhost:8000';

export default defineConfig({
  plugins: [react()],
  // Relative base so the production bundle works when served from the backend
  // at /app/ as well as from the dev server at /.
  base: './',
  server: {
    port: 5173,
    strictPort: false,
    proxy: {
      '/api': { target: BACKEND, changeOrigin: true },
      '/ws': { target: BACKEND, ws: true, changeOrigin: true },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    chunkSizeWarningLimit: 3000,
    rollupOptions: {
      output: {
        manualChunks: {
          monaco: ['monaco-editor'],
          vendor: ['react', 'react-dom', 'zustand'],
        },
      },
    },
  },
});
