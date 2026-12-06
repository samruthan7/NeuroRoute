import { NextRequest } from 'next/server'
import {
  appOrigin,
  backend,
  closeSession,
  ensureGuestToken,
  openSession,
  readBoundedBody,
  sessionToken,
  tokenFormat,
} from '@/lib/server'

export async function GET() {
  const existing = await sessionToken()
  if (existing) {
    try {
      const res = await backend('/api/v1/session', existing, {
        signal: AbortSignal.timeout(5000),
      })
      if (res.ok) {
        const data = (await res.json()) as { workspace_id: string }
        return Response.json(
          { authenticated: true, workspace_id: data.workspace_id, backend_available: true },
          { headers: { 'Cache-Control': 'no-store' } },
        )
      }
    } catch {
      return Response.json(
        { authenticated: true, workspace_id: null, backend_available: false, backend_waking: true },
        { headers: { 'Cache-Control': 'no-store' } },
      )
    }
  }
  const guest = await ensureGuestToken()
  if (!guest) {
    return Response.json(
      { authenticated: false, workspace_id: null, backend_available: false, backend_waking: true },
      { headers: { 'Cache-Control': 'no-store' } },
    )
  }
  return Response.json(
    {
      authenticated: true,
      workspace_id: guest.workspaceId ?? null,
      backend_available: true,
      guest: true,
    },
    { headers: { 'Cache-Control': 'no-store' } },
  )
}

export async function POST(request: NextRequest) {
  if (request.headers.get('origin') !== appOrigin()) {
    return new Response(null, { status: 403 })
  }
  const body = await readBoundedBody(request, 1024)
  if (body === null) return new Response(null, { status: 413 })
  let payload: { token?: string; action?: string } = {}
  try {
    payload = body ? JSON.parse(body) : {}
  } catch {
    return Response.json({ detail: 'Invalid request body.' }, { status: 400 })
  }
  if (payload.action === 'new_guest') {
    await closeSession()
    const guest = await ensureGuestToken()
    if (!guest) {
      return Response.json({ detail: 'Backend unavailable.' }, { status: 503 })
    }
    return Response.json(
      { authenticated: true, workspace_id: guest.workspaceId ?? null, guest: true },
      { headers: { 'Cache-Control': 'no-store' } },
    )
  }
  if (typeof payload.token !== 'string' || !tokenFormat.test(payload.token)) {
    return Response.json({ detail: 'Enter a valid workspace token.' }, { status: 400 })
  }
  try {
    const res = await backend('/api/v1/session', payload.token, {
      signal: AbortSignal.timeout(8000),
    })
    if (res.status === 401) {
      return Response.json({ detail: 'Workspace token rejected.' }, { status: 401 })
    }
    if (!res.ok) throw new Error('Backend error')
    await openSession(payload.token)
    return Response.json({ authenticated: true }, { headers: { 'Cache-Control': 'no-store' } })
  } catch {
    return Response.json({ detail: 'Workspace sign-in unavailable.' }, { status: 503 })
  }
}

export async function DELETE(request: NextRequest) {
  if (request.headers.get('origin') !== appOrigin()) {
    return new Response(null, { status: 403 })
  }
  await closeSession()
  return new Response(null, { status: 204 })
}
