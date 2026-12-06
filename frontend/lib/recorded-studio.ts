import { z } from 'zod'
import { graph, record } from './contracts'

export const recordedEvent = z.object({
  sequence:z.number().int().positive(), kind:z.string(), node_id:z.string().nullable(),
  graph_id:z.string().uuid(), payload:record,
})
export const candidate = z.object({
  correctness:z.number().nullable().optional(), latency:z.number().nullable().optional(),
  budget_latency:z.number().nullable().optional(), output_cap:z.number().optional(),
  eligible:z.boolean().optional(), budget_feasible:z.boolean().optional(), utility:z.number().nullable().optional(),
  compute:z.number().nullable().optional(), reason_codes:z.array(z.string()).optional(), method:z.string().optional(),
})
export const trace = z.object({
  slug:z.string(), title:z.string(), category:z.string(), difficulty:z.string(), task:z.string(),
  status:z.string(), client_wall_ms:z.number(), definition:graph, events:z.array(recordedEvent).min(1),
  routing:z.object({
    policy:z.string().optional(), profile:z.string().optional(),
    decision:z.object({selected:z.string().nullable().optional(), explanation:z.string().optional(),
      reason_codes:z.array(z.string()).optional(), candidates:z.record(z.string(),candidate)}),
  }),
})
export type Trace = z.infer<typeof trace>
type Candidate = z.infer<typeof candidate>

export function filterCandidate(id: string, row: Candidate, budget: {ms:number;tokens:number;allowStrong:boolean}) {
  const reasons:string[] = []
  const latency = row.budget_latency ?? row.latency
  if (!row.eligible || row.budget_feasible===false) reasons.push('Recorded policy excluded this candidate')
  if (!budget.allowStrong && id==='qwen-strong') reasons.push('Strong model disabled')
  if (latency==null) reasons.push('Latency estimate unavailable')
  else if (latency>budget.ms) reasons.push('Predicted latency exceeds the limit')
  if (row.output_cap===undefined) reasons.push('Output cap unavailable')
  else if (row.output_cap>budget.tokens) reasons.push('Recorded output cap exceeds the limit')
  return reasons
}

export function stateAt(run: Trace, cursor: number) {
  let definition = run.definition
  const states = new Map<string,z.infer<typeof recordedEvent>>()
  const visible = run.events.slice(0, cursor)
  for (const event of visible) {
    if (event.kind==='graph.revised') {
      const next = graph.safeParse(event.payload.definition)
      if (next.success) {
        definition = next.data
        const retained = Array.isArray(event.payload.retained) ? event.payload.retained : []
        for (const key of states.keys()) if (!retained.includes(key)) states.delete(key)
      }
    } else if (event.node_id && event.kind.startsWith('node.')) {
      states.set(event.node_id,event)
    }
  }
  return { definition, states, visible }
}
