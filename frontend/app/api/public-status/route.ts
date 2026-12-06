import { backend, tokenFormat } from '@/lib/server'

export async function GET(request: Request) {
  const token = process.env.STUDIO_STATUS_TOKEN
  const response = (value: object) => Response.json(value, {
    headers:{'Cache-Control':'public, s-maxage=30, stale-while-revalidate=15'},
  })
  if (!token || !tokenFormat.test(token)) return response({status:'not_configured'})
  const checkedAt = new Date().toISOString()
  try {
    const upstream = await backend('/readyz',token,{
      signal:AbortSignal.any([request.signal,AbortSignal.timeout(3500)]),
    })
    const data = await upstream.json()
    return response({
      status:upstream.ok && data.status==='ready' ? 'ready' : 'unavailable',
      checkedAt, models:typeof data.ollama_models==='boolean' ? data.ollama_models : null,
    })
  } catch {
    return response({status:'unavailable',checkedAt,models:null})
  }
}
