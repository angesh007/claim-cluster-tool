import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// Built files are served by review_server.py at /explorer/.
// In dev, /api is proxied to a running review_server.py.
export default defineConfig({
  plugins: [vue()],
  base: './',
  server: {
    port: 5173,
    proxy: { '/api': 'http://127.0.0.1:8777' },
  },
  build: { outDir: 'dist', emptyOutDir: true },
})
