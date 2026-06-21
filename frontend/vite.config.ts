import { resolve } from 'path'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  root: resolve('src/renderer'),
  base: './',
  build: {
    outDir: resolve('out/renderer'),
    emptyOutDir: true
  },
  resolve: {
    alias: {
      '@': resolve('src/renderer/src')
    }
  },
  plugins: [vue()],
  server: {
    port: 5173,
    strictPort: true
  }
})
