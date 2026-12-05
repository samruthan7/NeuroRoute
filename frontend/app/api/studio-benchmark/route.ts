import { backend, sessionToken } from '@/lib/server'
import primary from '../../../../artifacts/phase5a/results-v1/summary.json'
import recovery from '../../../../artifacts/phase5a/ablation-recovery-v1/summary.json'

export async function GET(request: Request) {
  const token = await sessionToken()
  if (!token) return Response.json({ detail:'authentication_required' }, {status:401})
  const id = process.env.STUDIO_BENCHMARK_ID ?? '327892bf-37c1-589f-8146-8c3973f63012'
  if (!/^[0-9a-f-]{36}$/.test(id)) return Response.json({ detail:'benchmark_unavailable' }, {status:503})
  try {
    const result = await backend('/api/v1/benchmarks/' + id,token,{signal:AbortSignal.any([request.signal,AbortSignal.timeout(10000)])})
    if (!result.ok) return Response.json({detail:'benchmark_unavailable'},{status:result.status})
    const publication = await result.json()
    const supplemental = id === '327892bf-37c1-589f-8146-8c3973f63012' &&
      publication.provenance?.result_sha256 === '667056fe53d123b45d76c8f72e6acfb47b033570344498ecaa2a2741fd7f321d' ? {
      hypotheses:primary.hypotheses, resources:primary.resources, residency:primary.provider_regimes,
      strongCalls:Object.fromEntries(Object.entries(primary.policies).filter(([key])=>key <= 'E').map(([key,row])=>[key,row.strong_calls])),
      incident:Object.fromEntries(Object.entries(primary.policies).filter(([key])=>key > 'E').map(([key,row])=>[key,{submitted:row.submitted,statuses:row.statuses}])),
      recovery,
    } : null
    return Response.json({publication,supplemental},{headers:{'Cache-Control':'private, no-store'}})
  } catch {
    return Response.json({detail:'benchmark_unavailable'},{status:503})
  }
}
