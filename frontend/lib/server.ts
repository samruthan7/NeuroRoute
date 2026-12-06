import 'server-only'
import { createCipheriv, createDecipheriv, randomBytes } from 'node:crypto'
import { cookies } from 'next/headers'
import { configuredOrigin, validateRuntime } from './runtime-config'

const cookie = 'neuroroute_session'
const lifetime = 3600
export const tokenFormat = /^[A-Za-z0-9_-]{43}$/
export const appOrigin = () => configuredOrigin('STUDIO_ORIGIN', 'http://localhost:3000').origin
function key() {
  const value = process.env.STUDIO_SESSION_KEY
  if (!value || !/^[a-f\d]{64}$/i.test(value)) throw new Error('Configure STUDIO_SESSION_KEY')
  return Buffer.from(value, 'hex')
}
export async function openSession(token: string, ttlSeconds = lifetime) {
  const nonce = randomBytes(12)
  const cipher = createCipheriv('aes-256-gcm', key(), nonce)
  const ciphertext = Buffer.concat([cipher.update(JSON.stringify({ token, expires: Date.now() + ttlSeconds * 1000 })), cipher.final()])
  const value = Buffer.concat([nonce, cipher.getAuthTag(), ciphertext]).toString('base64url')
  ;(await cookies()).set(cookie, value, { httpOnly: true, sameSite: 'lax', secure: appOrigin().startsWith('https:'), path: '/', maxAge: ttlSeconds })
}
export async function backendPublic(path: string, init: RequestInit = {}) {
  validateRuntime()
  const upstream = configuredOrigin('NEUROROUTE_API_ORIGIN', 'http://127.0.0.1:8000')
  const headers = new Headers(init.headers)
  const password = process.env.STUDIO_NGROK_PASSWORD
  if (password) {
    headers.set('Authorization', 'Basic ' + Buffer.from('neuroroute-studio:' + password).toString('base64'))
    headers.set('ngrok-skip-browser-warning', '1')
  }
  if (process.env.STUDIO_ACCESS_CLIENT_ID && process.env.STUDIO_ACCESS_CLIENT_SECRET) {
    headers.set('CF-Access-Client-Id', process.env.STUDIO_ACCESS_CLIENT_ID)
    headers.set('CF-Access-Client-Secret', process.env.STUDIO_ACCESS_CLIENT_SECRET)
  }
  const target = new URL(upstream.origin + path)
  if (!path.startsWith('/') || target.origin !== upstream.origin) throw new Error('Invalid backend path')
  return fetch(target, { ...init, headers, cache: 'no-store', redirect: 'error' })
}
export async function ensureGuestToken(): Promise<{ token: string; workspaceId?: string; created: boolean } | null> {
  const existing = await sessionToken()
  if (existing) return { token: existing, created: false }
  const headers = new Headers({ 'Content-Type': 'application/json' })
  if (process.env.GUEST_PROVISION_SECRET) {
    headers.set('X-NeuroRoute-Guest-Secret', process.env.GUEST_PROVISION_SECRET)
  }
  try {
    const res = await backendPublic('/api/v1/guest/session', {
      method: 'POST',
      headers,
      signal: AbortSignal.timeout(8000),
    })
    if (!res.ok) return null
    const data = (await res.json()) as { token?: string; workspace_id?: string }
    if (!data?.token || !tokenFormat.test(data.token)) return null
    await openSession(data.token, 24 * 3600)
    return { token: data.token, workspaceId: data.workspace_id, created: true }
  } catch {
    return null
  }
}
export async function closeSession() {
  ;(await cookies()).delete(cookie)
}
export async function readBoundedBody(request: Request, maxBytes: number) {
  const reader = request.body?.getReader()
  if (!reader) return undefined
  const chunks: Uint8Array[] = []
  let size = 0
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) return Buffer.concat(chunks).toString()
      size += value.byteLength
      if (size > maxBytes) {
        await reader.cancel()
        return null
      }
      chunks.push(value)
    }
  } finally {
    reader.releaseLock()
  }
}
export async function sessionToken(): Promise<string | null> {
  const value = (await cookies()).get(cookie)?.value
  if (!value) return null
  try {
    const buffer = Buffer.from(value, 'base64url')
    const decipher = createDecipheriv('aes-256-gcm', key(), buffer.subarray(0, 12))
    decipher.setAuthTag(buffer.subarray(12, 28))
    const { token, expires } = JSON.parse(Buffer.concat([decipher.update(buffer.subarray(28)), decipher.final()]).toString())
    return expires > Date.now() && tokenFormat.test(token) ? token : null
  } catch {
    return null
  }
}
export async function backend(path: string, token: string, init: RequestInit = {}) {
  validateRuntime()
  const upstream = configuredOrigin('NEUROROUTE_API_ORIGIN', 'http://127.0.0.1:8000')
  const headers = new Headers(init.headers)
  for (const name of ['X-NeuroRoute-Owner-Authorization', 'ngrok-skip-browser-warning',
    'CF-Access-Client-Id', 'CF-Access-Client-Secret']) headers.delete(name)
  const owner = 'Bearer ' + token
  const password = process.env.STUDIO_NGROK_PASSWORD
  if (password) {
    headers.set('Authorization', 'Basic ' + Buffer.from('neuroroute-studio:' + password).toString('base64'))
    headers.set('X-NeuroRoute-Owner-Authorization', owner)
    headers.set('ngrok-skip-browser-warning', '1')
  } else {
    headers.set('Authorization', owner)
  }
  if (process.env.STUDIO_ACCESS_CLIENT_ID && process.env.STUDIO_ACCESS_CLIENT_SECRET) {
    headers.set('CF-Access-Client-Id', process.env.STUDIO_ACCESS_CLIENT_ID)
    headers.set('CF-Access-Client-Secret', process.env.STUDIO_ACCESS_CLIENT_SECRET)
  }
  const target = new URL(upstream.origin + path)
  if (!path.startsWith('/') || target.origin !== upstream.origin) throw new Error('Invalid backend path')
  const response = await fetch(target, { ...init, headers, cache: 'no-store', redirect: 'error' })
  if (password && /^basic\b/i.test(response.headers.get('WWW-Authenticate') ?? '')) {
    await response.body?.cancel()
    throw new Error('Studio gateway authentication failed')
  }
  return response
}
