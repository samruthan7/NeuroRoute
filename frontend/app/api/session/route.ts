import { appOrigin, backend, closeSession, openSession, readBoundedBody, tokenFormat } from '@/lib/server'
import { NextRequest } from 'next/server'

export async function POST(request: NextRequest) {
  if (request.headers.get('origin') !== appOrigin()) return new Response(null, { status: 403 })
  let payload
  try {
    const body = await readBoundedBody(request, 1024)
    if (body === null) return new Response(null, { status: 413 })
    payload = JSON.parse(body ?? '')
  } catch {
    return Response.json({ detail: 'Enter a valid workspace token.' }, { status: 400 })
  }
  if (typeof payload?.token !== 'string' || !tokenFormat.test(payload.token)) {
    return Response.json({ detail: 'Enter a valid workspace token.' }, { status: 400 })
  }
  try {
    const response = await backend('/api/v1/session', payload.token, { signal: AbortSignal.timeout(8000) })
    if (response.status === 401) return Response.json({ detail: 'Workspace token rejected.' }, { status: 401 })
    if (!response.ok) throw new Error()
    await openSession(payload.token)
    return Response.json({ ok: true }, { headers: { 'Cache-Control': 'no-store' } })
  } catch {
    return Response.json({ detail: 'Workspace sign-in is unavailable. Check the backend and Studio configuration.' }, { status: 503 })
  }
}
export async function DELETE(request: NextRequest) {
  if (request.headers.get('origin') !== appOrigin()) return new Response(null, { status: 403 })
  await closeSession()
  return new Response(null, { status: 204 })
}
