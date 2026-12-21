import { readFileSync, existsSync } from 'node:fs'
import { parseEnv } from 'node:util'

const file = new URL('./.env', import.meta.url)
const env = existsSync(file) ? parseEnv(readFileSync(file, 'utf8')) : {}

const host = process.env.FRONTEND_HOST ?? env.FRONTEND_HOST ?? '0.0.0.0'
const port = Number(process.env.FRONTEND_PORT ?? env.FRONTEND_PORT ?? 5173)
if (!host || !Number.isInteger(port) || port < 1 || port > 65535) {
  throw new Error('请检查 FRONTEND_HOST 和 FRONTEND_PORT')
}

const target = new URL(process.env.BACKEND_URL ?? env.BACKEND_URL ?? 'http://127.0.0.1:18765')
if (!['http:', 'https:'].includes(target.protocol) ||
    target.username || target.password || target.pathname !== '/' ||
    target.search || target.hash || ['0.0.0.0', '[::]'].includes(target.hostname)) {
  throw new Error('BACKEND_URL 必须是前端服务可访问的 HTTP 或 HTTPS 后端地址')
}

export const frontend = { host, port }
export const backendUrl = target.origin

export function frontendUrl(probe = true) {
  const address = probe && host === '0.0.0.0' ? '127.0.0.1' : probe && host === '::' ? '::1' : host
  return `http://${address.includes(':') ? `[${address}]` : address}:${port}`
}
