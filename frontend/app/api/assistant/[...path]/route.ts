import { NextRequest } from 'next/server'
import { appOrigin, backend, ensureGuestToken } from '@/lib/server'

export const maxDuration = 150

const uuid = '[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}'
const allowReads = new RegExp(
  `^(conversations|conversations/${uuid}/messages|executions|executions/${uuid}|executions/${uuid}/report|analytics|documents)$`,
)
const allowWrites = new RegExp(
  `^(conversations|conversations/${uuid}|chat|executions/${uuid}/cancel|feedback|documents|documents/${uuid})$`,
)

async function proxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params
  if (path.some((seg) => !/^[a-z0-9_-]+$/.test(seg))) {
    return new Response(null, { status: 404 })
  }
  const endpoint = path.join('/')
  const method = request.method
  const isWrite = method === 'POST' || method === 'PATCH' || method === 'DELETE'
  if (!(isWrite ? allowWrites : allowReads).test(endpoint)) {
    return new Response(null, { status: 404 })
  }
  if (isWrite) {
    const origin = request.headers.get('origin')
    if (origin !== appOrigin()) {
      return new Response(null, { status: 403 })
    }
  }

  const session = await ensureGuestToken()
  if (!session) {
    return Response.json({ detail: 'backend_unavailable' }, { status: 503 })
  }

  const query = request.nextUrl.searchParams.toString()
  const targetPath = '/api/v1/assistant/' + endpoint + (query ? '?' + query : '')
  const streaming = endpoint === 'chat'
  const isMultipart = (request.headers.get('content-type') ?? '').includes('multipart/form-data')

  const headers = new Headers()
  const contentTypeIn = request.headers.get('content-type')
  if (contentTypeIn && isWrite && method !== 'DELETE') {
    headers.set('Content-Type', contentTypeIn)
  }

  let body: BodyInit | undefined
  if (isWrite && method !== 'DELETE') {
    const maxBytes = isMultipart ? 3 * 1024 * 1024 : 8 * 1024 * 1024
    const buf = await request.arrayBuffer()
    if (buf.byteLength > maxBytes) {
      return new Response(null, { status: 413 })
    }
    body = buf
  }

  try {
    const upstream = await backend(targetPath, session.token, {
      method,
      headers,
      body,
      signal: streaming
        ? request.signal
        : AbortSignal.any([request.signal, AbortSignal.timeout(120000)]),
    })
    if (upstream.status === 204) {
      return new Response(null, { status: 204 })
    }
    const contentType = upstream.headers.get('content-type') ?? 'application/json'
    const responseHeaders = new Headers({
      'Content-Type': contentType,
      'Cache-Control': 'private, no-store',
      'X-Content-Type-Options': 'nosniff',
      'X-Accel-Buffering': 'no',
    })
    const retryAfter = upstream.headers.get('retry-after')
    if (upstream.status === 429 && retryAfter) {
      responseHeaders.set('Retry-After', retryAfter)
    }
    return new Response(upstream.body, {
      status: upstream.status,
      headers: responseHeaders,
    })
  } catch {
    return Response.json({ detail: 'backend_unavailable' }, { status: 503 })
  }
}

export { proxy as DELETE, proxy as GET, proxy as PATCH, proxy as POST }
