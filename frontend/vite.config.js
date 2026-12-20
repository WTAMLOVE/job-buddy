import { readFileSync, existsSync } from 'node:fs'
import { parseEnv } from 'node:util'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

function settings(file, prefix, defaultPort) {
  const env = existsSync(file) ? parseEnv(readFileSync(file, 'utf8')) : {}
  const host = process.env[`${prefix}_HOST`] ?? env[`${prefix}_HOST`] ?? '127.0.0.1'
  const port = Number(process.env[`${prefix}_PORT`] ?? env[`${prefix}_PORT`] ?? defaultPort)
  if (!host || !Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error(`请检查 ${prefix}_HOST 和 ${prefix}_PORT`)
  }
  return { host, port }
}

const frontend = settings(new URL('./.env', import.meta.url), 'FRONTEND', 5173)
const backend = settings(new URL('../server/.env', import.meta.url), 'BACKEND', 18765)
const proxyHost = backend.host === '0.0.0.0' ? '127.0.0.1'
  : backend.host === '::' ? '::1' : backend.host
const proxyAddress = proxyHost.includes(':') ? `[${proxyHost}]` : proxyHost

export default defineConfig({
  plugins: [vue()],
  server: {
    ...frontend,
    strictPort: true,
    proxy: { '/api': { target: `http://${proxyAddress}:${backend.port}`, changeOrigin: true } },
  },
})
