import { NextRequest } from 'next/server'
import { appOrigin, backend, readBoundedBody, sessionToken } from '@/lib/server'

export const maxDuration = 150

const uuid = '[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}'
const reads = new RegExp('^(session|components|healthz|readyz|system/(?:resources|nli)|models/status|routing/policies|graphs|evidence|benchmarks/' + uuid + '|graphs/' + uuid + '(?:/(?:nodes|telemetry|verification|retrieval|events))?|runs/' + uuid + '(?:/(?:routing|telemetry))?)$')
const writes = new RegExp('^(graphs/(?:compile|execute|' + uuid + '/cancel)|routing/preview|runs|evidence)$')
async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params
  if (path.some((segment) => !/^[a-z0-9_-]+$/.test(segment))) return new Response(null, { status: 404 })
  const endpoint = path.join('/')
  const write = request.method === 'POST'
  if (!(write ? writes : reads).test(endpoint)) return new Response(null, { status: 404 })
  if (write && request.headers.get('origin') !== appOrigin()) return new Response(null, { status: 403 })
  const token = await sessionToken()
  if (!token) return Response.json({ detail: 'authentication_required' }, { status: 401 })
  const prefix = ['healthz', 'readyz'].includes(endpoint) ? '/' : '/api/v1/'
  const query = new URLSearchParams()
  if (['graphs', 'evidence'].includes(endpoint) && !write) {
    const fields = endpoint === 'graphs'
      ? ['offset', 'limit', 'status', 'policy', 'created_from', 'created_before', 'task']
      : ['offset', 'limit']
    for (const field of fields) {
      const value = request.nextUrl.searchParams.get(field)
      if (value !== null) query.set(field, value)
    }
  }
  const headers = new Headers()
  const streaming = endpoint.endsWith('/events')
  if (streaming && request.headers.has('last-event-id')) headers.set('Last-Event-ID', request.headers.get('last-event-id')!)
  if (request.headers.has('idempotency-key')) headers.set('Idempotency-Key', request.headers.get('idempotency-key')!)
  try {
    const body = write ? await readBoundedBody(request, 16384) : undefined
    if (body === null) return new Response(null, { status: 413 })
    if (write) headers.set('Content-Type', 'application/json')
    const upstream = await backend(prefix + endpoint + (query.size ? '?' + query : ''), token, {
      method: request.method, headers, body,
      signal: streaming ? request.signal : AbortSignal.any([request.signal, AbortSignal.timeout(125000)]),
    })
    const contentType = upstream.headers.get('content-type') ?? 'application/json'
    const expectedType = streaming && upstream.ok ? 'text/event-stream' : 'application/json'
    if (contentType.split(';', 1)[0].trim().toLowerCase() !== expectedType) {
      await upstream.body?.cancel()
      if (upstream.status === 429) {
        return Response.json({ detail: 'rate_limited' }, { status: 429, headers: { 'Cache-Control': 'no-store' } })
      }
      throw new Error('Unexpected backend response')
    }
    const responseHeaders = new Headers({
      'Content-Type': contentType, 'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff', 'X-Accel-Buffering': 'no',
    })
    const retryAfter = upstream.headers.get('retry-after')
    if (upstream.status === 429 && retryAfter && /^\d{1,5}$/.test(retryAfter)) {
      responseHeaders.set('Retry-After', retryAfter)
    }
    return new Response(upstream.body, { status: upstream.status, headers: responseHeaders })
  } catch {
    return Response.json({ detail: 'backend_unavailable' }, { status: 503 })
  }
}
export { proxy as GET, proxy as POST }
