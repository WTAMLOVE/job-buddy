import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { frontend, backendUrl } from './config.js'

export default defineConfig({
  plugins: [vue()],
  server: {
    ...frontend,
    strictPort: true,
    proxy: { '/api': { target: backendUrl, changeOrigin: true } },
  },
})
