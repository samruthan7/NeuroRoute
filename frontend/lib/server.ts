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
export async function openSession(token: string) {
  const nonce = randomBytes(12)
  const cipher = createCipheriv('aes-256-gcm', key(), nonce)
  const ciphertext = Buffer.concat([cipher.update(JSON.stringify({ token, expires: Date.now() + lifetime * 1000 })), cipher.final()])
  const value = Buffer.concat([nonce, cipher.getAuthTag(), ciphertext]).toString('base64url')
  ;(await cookies()).set(cookie, value, { httpOnly: true, sameSite: 'strict', secure: appOrigin().startsWith('https:'), path: '/', maxAge: lifetime })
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
  headers.set('Authorization', 'Bearer ' + token)
  if (upstream.protocol === 'https:' && process.env.STUDIO_ACCESS_CLIENT_ID && process.env.STUDIO_ACCESS_CLIENT_SECRET) {
    headers.set('CF-Access-Client-Id', process.env.STUDIO_ACCESS_CLIENT_ID)
    headers.set('CF-Access-Client-Secret', process.env.STUDIO_ACCESS_CLIENT_SECRET)
  }
  return fetch(upstream.origin + path, { ...init, headers, cache: 'no-store', redirect: 'error' })
}
