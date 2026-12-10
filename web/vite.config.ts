import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// In dev, /api and /extractor go to the FastAPI server (python -m uvicorn server:app --port 8000).
// In production, Cloudflare Pages Functions (functions/) proxy them to the hosted API.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
      '/extractor': 'http://localhost:8000',
    },
  },
});
