import { z } from 'zod'
export const uuid = z.string().uuid()
export const record = z.record(z.string(), z.unknown())
export const status = z.enum(['queued','running','completed','failed','timed_out','cancelled','abstained'])
export const terminal = new Set(['completed','failed','timed_out','cancelled','abstained'])
export const node = z.object({ id: z.string(), operation: z.string(), component: z.string().nullable(), dependencies: z.array(z.string()), resource: z.string(), output: z.array(z.string()) }).passthrough()
export const graph = z.object({ id: uuid, revision: z.number().int(), family: z.string(), nodes: z.array(node), verify_answer: z.boolean(), outputs: z.array(z.string()) }).passthrough()
export const snapshot = z.object({ id: uuid, definition: graph, status, routing: record, event_cursor: z.number().int().nonnegative() })
export const journalEvent = z.object({ graph_id: uuid, sequence: z.number().int().positive(), kind: z.string(), node_id: z.string().nullable(), payload: record, created_at: z.string() })
export const accepted = z.object({ graph_id: uuid, status })
export const runAccepted = z.object({ run_id: uuid, status: z.string() })
export const history = z.array(z.object({ id: uuid, family: z.string(), status, created_at: z.string(), policy: z.enum(['capability','learned','fixed-strong']).nullable() }))
export const hostResources = z.object({
  scope: z.literal('host'), sampled_at: z.iso.datetime({ offset:true }),
  cpu_percent: z.number().nullable(), ram_percent: z.number().nullable(),
  ram_available_bytes: z.number().nullable(), gpu_utilization_percent: z.number().nullable(),
  gpu_memory_mib: z.number().nullable(), gpu_memory_total_mib: z.number().nullable(),
  gpu_memory_percent: z.number().nullable(),
  gpu_temperature_c: z.number().nullable(),
})
export const nliReadiness = z.object({
  registered: z.literal(true), available: z.boolean(),
  status: z.enum(['available','unavailable','initialized','initialization_failure','execution_failure']),
  observed_at: z.iso.datetime({ offset:true }).nullable(),
  numerical_reliability: z.null(), semantic_acceptance: z.literal(false),
})
export const retrieval = z.object({
  metric: z.literal('cosine_similarity'),
  batches: z.array(z.object({
    sequence: z.number(), node_id: z.string(),
    chunks: z.array(z.object({ document_id:uuid, chunk_id:uuid, source:z.string(), similarity:z.number().min(-1).max(1).nullable() })),
  })),
})
export const evidence = z.array(z.object({ id: uuid, source: z.string() }))
export const policies = z.array(z.object({ mode: z.string(), version: z.string(), available: z.boolean(), authorized: z.boolean(), default: z.boolean() }))
export const budget = z.object({ deadline_seconds: z.number().min(0.1).max(120), max_output_tokens: z.number().int().min(1).max(512), max_attempts: z.number().int().min(1).max(12) })
const cohort = z.record(z.string(), z.object({ submitted: z.number(), correct: z.number() }))
const metrics = z.record(z.string(), z.number().nullable())
export const benchmark = z.object({
  id: uuid, provenance: z.record(z.string(), z.string()), pareto_policies: z.array(z.string()), limitations: z.array(z.string()),
  comparisons: z.array(z.object({ challenger: z.string(), baseline: z.string(), task_pairs: z.number(), effects: metrics,
    confidence_intervals: z.record(z.string(), z.tuple([z.number(),z.number()]).nullable()) })),
  policies: z.record(z.string(), z.object({ submitted: z.number(), overall_correct: z.number(), overall_accuracy: z.number(),
    selective_accuracy: z.number().nullable(), answer_coverage: z.number(), statuses: z.record(z.string(), z.number()),
    all_submission_latency_ms: z.object({mean:z.number().nullable(),median:z.number().nullable(),p95:z.number().nullable()}),
    component_counts: z.record(z.string(), z.number()), compute: metrics, verification: metrics, escalation: metrics,
    category: cohort, difficulty: cohort, routing: z.record(z.string(), z.number()) })),
})
export type Graph = z.infer<typeof graph>
export type JournalEvent = z.infer<typeof journalEvent>
