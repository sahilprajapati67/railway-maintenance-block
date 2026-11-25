import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          const path = id.replaceAll('\\', '/')
          if (/\/node_modules\/(react|react-dom|scheduler)\//.test(path)) return 'react-vendor'
          if (/\/node_modules\/(leaflet|react-leaflet)\//.test(path)) return 'leaflet-vendor'
          if (/\/node_modules\/(recharts|d3-[^/]+|victory-vendor)\//.test(path)) return 'charts-vendor'
        },
      },
    },
  },

  // Development server — proxies /api to the FastAPI backend so the
  // frontend dev server and the API share the same origin in dev mode.
  server: {
    host: '127.0.0.1',
    port: 5300,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        ws: true,
      },
      '/ws': {
        target: 'ws://localhost:8000',
        ws: true,
        changeOrigin: true,
      },
    },
  },

  // Vitest configuration
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.js'],
    css: false,
    // Exclude Playwright e2e tests from vitest
    exclude: ['**/node_modules/**', '**/e2e/**'],
  },
})
