const loopback = new Set(['localhost', '127.0.0.1', '[::1]'])

export function configuredOrigin(name: string, fallback: string) {
  const url = new URL(process.env[name] ?? fallback)
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password ||
      url.pathname !== '/' || url.search || url.hash) {
    throw new Error('Invalid Studio origin configuration')
  }
  return url
}

export function validateRuntime() {
  const mode = process.env.STUDIO_MODE ?? 'development'
  const app = configuredOrigin('STUDIO_ORIGIN', 'http://localhost:3000')
  const api = configuredOrigin('NEUROROUTE_API_ORIGIN', 'http://127.0.0.1:8000')
  if (mode === 'development') return
  const key = process.env.STUDIO_SESSION_KEY ?? ''
  if (!['production', 'container'].includes(mode) || !/^[a-f\d]{64}$/i.test(key) ||
      new Set(key.toLowerCase()).size < 8 ||
      (app.protocol !== 'https:' && !loopback.has(app.hostname)) ||
      (api.protocol !== 'https:' && !loopback.has(api.hostname) &&
        !(mode === 'container' && api.origin === 'http://backend:8000'))) {
    throw new Error('Invalid Studio production configuration')
  }
  const id = process.env.STUDIO_ACCESS_CLIENT_ID
  const secret = process.env.STUDIO_ACCESS_CLIENT_SECRET
  if (Boolean(id) !== Boolean(secret) || (id && api.protocol !== 'https:')) {
    throw new Error('Invalid Studio upstream access configuration')
  }
}
