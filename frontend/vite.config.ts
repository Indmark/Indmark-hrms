import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import path from 'path';
import { defineConfig, loadEnv } from 'vite';

// One .env at the repository root is shared with the backend. Only VITE_* values reach browser code.
const envDir = path.resolve(import.meta.dirname, '..');

// The FastAPI backend (backend/) serves /api and /uploads; in development Vite forwards them.
export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, envDir, ''), ...process.env };
  const backend = env.VITE_BACKEND_URL || 'http://localhost:8000';
  const proxy = {
    '/api': { target: backend, changeOrigin: true },
    '/uploads': { target: backend, changeOrigin: true },
  };

  return {
    envDir,
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: {
        '@': path.resolve(import.meta.dirname, '.'),
      },
    },
    server: {
      port: 3000,
      proxy,
      // HMR can be turned off with DISABLE_HMR=true (saves CPU while files are edited by tools).
      hmr: env.DISABLE_HMR !== 'true',
      watch: env.DISABLE_HMR === 'true' ? null : {},
    },
    preview: { port: 3000, proxy },
  };
});
