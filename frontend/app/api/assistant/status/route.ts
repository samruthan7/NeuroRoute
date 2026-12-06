import { backendPublic } from '@/lib/server'

export async function GET(request: Request) {
  try {
    const upstream = await backendPublic('/api/v1/assistant/status', {
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(5000)]),
    })
    if (!upstream.ok) {
      const waking = upstream.status === 502 || upstream.status === 503 || upstream.status === 504
      return Response.json(
        {
          backend_available: false,
          backend_waking: waking,
          live_inference_available: false,
          vision_available: false,
          audio_available: false,
          embedding_available: false,
          nli_available: false,
          trained_estimators_available: false,
          models: [],
          tools: [],
          provider_health: [],
        },
        { status: 200, headers: { 'Cache-Control': 'no-store' } },
      )
    }
    const data = await upstream.json()
    return Response.json(
      { backend_available: true, backend_waking: false, ...data },
      { status: 200, headers: { 'Cache-Control': 'no-store' } },
    )
  } catch {
    return Response.json(
      {
        backend_available: false,
        backend_waking: true,
        live_inference_available: false,
        vision_available: false,
        audio_available: false,
        embedding_available: false,
        nli_available: false,
        trained_estimators_available: false,
        models: [],
        tools: [],
        provider_health: [],
      },
      { status: 200, headers: { 'Cache-Control': 'no-store' } },
    )
  }
}
