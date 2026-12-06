import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { backend } from '@/lib/server'

vi.mock('server-only', () => ({}))
vi.mock('next/headers', () => ({}))

const owner = 'A'.repeat(43)
const password = 'ab129e59cbea0137637f0b891d5ef6a2'.repeat(2)

beforeEach(() => {
  vi.stubEnv('STUDIO_MODE', 'production')
  vi.stubEnv('STUDIO_SESSION_KEY', '0123456789abcdef'.repeat(4))
  vi.stubEnv('STUDIO_ORIGIN', 'https://studio.example')
  vi.stubEnv('STUDIO_ACCESS_CLIENT_ID', '')
  vi.stubEnv('STUDIO_ACCESS_CLIENT_SECRET', '')
  vi.stubEnv('STUDIO_NGROK_PASSWORD', '')
})

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

test('ngrok sends the two credentials in separate headers and disables redirects', async () => {
  vi.stubEnv('NEUROROUTE_API_ORIGIN', 'https://studio-fixture.ngrok-free.dev')
  vi.stubEnv('STUDIO_NGROK_PASSWORD', password)
  const fetch = vi.fn().mockResolvedValue(Response.json({ ok: true }))
  vi.stubGlobal('fetch', fetch)

  await backend('/api/v1/session', owner, { headers: { 'X-NeuroRoute-Owner-Authorization': 'spoofed' } })

  const [target, init] = fetch.mock.calls[0]
  expect(target.href).toBe('https://studio-fixture.ngrok-free.dev/api/v1/session')
  expect(init.redirect).toBe('error')
  expect(init.headers.get('Authorization')).toBe('Basic ' + Buffer.from('neuroroute-studio:' + password).toString('base64'))
  expect(init.headers.get('X-NeuroRoute-Owner-Authorization')).toBe('Bearer ' + owner)
  expect(init.headers.get('CF-Access-Client-Id')).toBeNull()
})

test('ngrok fails closed with missing credentials, insecure origin, or competing Cloudflare credentials', async () => {
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  vi.stubEnv('NEUROROUTE_API_ORIGIN', 'https://studio-fixture.ngrok-free.dev')
  await expect(backend('/api/v1/session', owner)).rejects.toThrow('upstream access configuration')
  vi.stubEnv('STUDIO_NGROK_PASSWORD', password)
  vi.stubEnv('NEUROROUTE_API_ORIGIN', 'http://studio-fixture.ngrok-free.dev')
  await expect(backend('/api/v1/session', owner)).rejects.toThrow('upstream access configuration')
  vi.stubEnv('NEUROROUTE_API_ORIGIN', 'https://studio-fixture.ngrok-free.dev')
  vi.stubEnv('STUDIO_ACCESS_CLIENT_ID', 'fixture-id')
  vi.stubEnv('STUDIO_ACCESS_CLIENT_SECRET', 'fixture-secret')
  await expect(backend('/api/v1/session', owner)).rejects.toThrow('upstream access configuration')
  expect(fetch).not.toHaveBeenCalled()
})

test('Cloudflare still forwards its service pair and the owner bearer', async () => {
  vi.stubEnv('NEUROROUTE_API_ORIGIN', 'https://backend.example')
  vi.stubEnv('STUDIO_ACCESS_CLIENT_ID', 'fixture-id')
  vi.stubEnv('STUDIO_ACCESS_CLIENT_SECRET', 'fixture-secret')
  const fetch = vi.fn().mockResolvedValue(Response.json({ ok: true }))
  vi.stubGlobal('fetch', fetch)
  await backend('/api/v1/session', owner)
  const { headers } = fetch.mock.calls[0][1]
  expect(headers.get('Authorization')).toBe('Bearer ' + owner)
  expect(headers.get('CF-Access-Client-Id')).toBe('fixture-id')
  expect(headers.get('CF-Access-Client-Secret')).toBe('fixture-secret')
  expect(headers.get('X-NeuroRoute-Owner-Authorization')).toBeNull()
})

test('ngrok gateway rejection is distinguished from an invalid owner bearer', async () => {
  vi.stubEnv('NEUROROUTE_API_ORIGIN', 'https://studio-fixture.ngrok-free.dev')
  vi.stubEnv('STUDIO_NGROK_PASSWORD', password)
  const fetch = vi.fn()
    .mockResolvedValueOnce(new Response(null, { status: 401, headers: { 'WWW-Authenticate': 'Basic realm="ngrok"' } }))
    .mockResolvedValueOnce(new Response(null, { status: 401, headers: { 'WWW-Authenticate': 'Bearer' } }))
  vi.stubGlobal('fetch', fetch)
  await expect(backend('/api/v1/session', owner)).rejects.toThrow('gateway authentication failed')
  expect((await backend('/api/v1/session', owner)).status).toBe(401)
})
