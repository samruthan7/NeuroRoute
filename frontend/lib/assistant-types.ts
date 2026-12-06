export type OperatingMode = 'fast' | 'adaptive' | 'thorough'
export type RoutingPreference = 'adaptive' | 'capability' | 'learned' | 'fixed_fast' | 'fixed_strong'

export interface RegisteredModelInfo {
  id: string
  model_name: string
  provider: string
  tier: string
  modalities: string[]
  task_categories: string[]
  context_limit: number
  max_output_tokens: number
  estimated_latency_ms: number
  measured_latency_ms: number | null
  available: boolean
  supports_streaming: boolean
  calibrated_routing_supported: boolean
  limitations: string[]
}

export interface ToolInfo {
  id: string
  name: string
  description: string
  category: string
  permission: string
  timeout_seconds: number
  available: boolean
  limitations: string[]
}

export interface ProviderHealthInfo {
  provider: string
  model_id: string
  circuit_state: 'closed' | 'open' | 'half_open'
  recent_requests: number
  error_rate: number
  rate_limit_hits: number
  avg_latency_ms: number | null
  available: boolean
}

export interface AssistantStatus {
  backend_available: boolean
  backend_waking?: boolean
  live_inference_available: boolean
  vision_available: boolean
  audio_available: boolean
  embedding_available: boolean
  nli_available: boolean
  trained_estimators_available: boolean
  models: RegisteredModelInfo[]
  tools: ToolInfo[]
  provider_health: ProviderHealthInfo[]
}

export interface ConversationItem {
  id: string
  title: string
  summary: string | null
  context_tokens_used: number
  created_at: string
  updated_at: string
}

export interface DocumentItem {
  id: string
  source: string
  chunks: number
}

export interface CandidateEvaluation {
  component_id: string
  model_name: string | null
  provider: string
  tier: string
  compatible: boolean
  available: boolean
  health_state: string
  predicted_correctness: number | null
  prediction_scope: 'trained_artifact_direct' | 'original_qwen_reference_only' | 'unavailable'
  estimated_latency_ms: number | null
  measured_latency_ms: number | null
  rejection_reasons: string[]
  selected: boolean
}

export interface RoutingSummary {
  policy_used: string
  trained_estimator_participated: boolean
  trained_estimator_version: string | null
  feature_schema: string
  selected_component: string | null
  selected_model: string | null
  selected_provider: string | null
  selected_tier: string | null
  fallback_chain: string[]
  explanation: string
  reason_codes: string[]
  candidates: CandidateEvaluation[]
  qwen_reference_estimates?: Record<string, Record<string, unknown>>
}

export interface BudgetAllocation {
  mode: OperatingMode
  max_wall_ms: number
  max_output_tokens: number
  max_model_calls: number
  max_escalations: number
  max_retrievals: number
  max_tool_calls: number
  max_graph_nodes: number
  consumed_wall_ms: number
  consumed_output_tokens: number
  consumed_input_tokens: number
  consumed_model_calls: number
  consumed_escalations: number
  consumed_retrievals: number
  consumed_tool_calls: number
}

export interface AgentNodeSpec {
  id: string
  label: string
  node_type: string
  component: string
  status: 'pending' | 'queued' | 'running' | 'completed' | 'failed' | 'skipped'
  revision: number
  dependencies: string[]
  started_at?: string | null
  finished_at?: string | null
  wall_ms?: number | null
  input_summary?: string | null
  output_summary?: string | null
  input_tokens?: number | null
  output_tokens?: number | null
  error_detail?: string | null
}

export interface AgentEdgeSpec {
  source: string
  target: string
  conditional?: boolean
  label?: string | null
}

export interface AgentExecutionGraph {
  execution_id: string
  revision: number
  parallel_branches: boolean
  nodes: AgentNodeSpec[]
  edges: AgentEdgeSpec[]
}

export interface VerificationSummary {
  status:
    | 'exact_verified'
    | 'evidence_supported'
    | 'verification_inconclusive'
    | 'verification_failed'
    | 'not_independently_verified'
    | 'insufficient_evidence'
  route_success_estimate: number | null
  route_estimate_scope: string
  evidence_sufficiency: 'sufficient' | 'partial' | 'insufficient' | 'not_applicable'
  calibrated_answer_confidence: null
  explanation: string
  findings: Array<{
    verifier: string
    status: string
    reason: string
    wall_ms: number
    details?: Record<string, unknown>
  }>
  wall_ms: number
}

export interface RetrievedCitation {
  document_id: string
  chunk_id: string
  source: string
  excerpt: string
  similarity: number | null
  retrieval_method: 'pgvector_cosine' | 'lexical_fallback'
}

export interface EscalationRecord {
  revision: number
  trigger: string
  from_component: string
  to_component: string
  action: string
  remaining_budget_ms: number
  outcome: string
}

export interface ExecutionTelemetry {
  models_used: string[]
  tools_used: string[]
  routing_policy: string
  verification_status: string
  escalation_count: number
  total_wall_ms: number
  ttft_ms: number | null
  load_ms: number | null
  generation_ms: number | null
  retrieval_ms: number | null
  verification_ms: number | null
  input_tokens: number | null
  output_tokens: number | null
  strong_model_calls: number
  cost_usd: number | null
  cost_estimated: boolean
  termination_reason: string
}

export interface ComplexityAssessment {
  assessment_method: string
  task_category: string
  complexity_level: 'low' | 'medium' | 'high'
  modalities: string[]
  required_capabilities: string[]
  estimated_input_tokens: number
  estimated_subtasks: number
  requires_retrieval: boolean
  requires_verification: boolean
  recommended_tier: string
  recommended_strategy: string
}

export interface LiveExecutionTrace {
  executionId: string
  status: string
  assessment?: ComplexityAssessment
  budget?: BudgetAllocation
  routing?: RoutingSummary
  graph?: AgentExecutionGraph
  events: Array<{
    sequence: number
    kind: string
    timestamp: string
    node_id?: string | null
    payload: Record<string, unknown>
  }>
  verification?: VerificationSummary
  telemetry?: ExecutionTelemetry
  citations: RetrievedCitation[]
  escalations: EscalationRecord[]
  toolResults: Array<{
    tool_id: string
    status: string
    summary: string
    wall_ms: number
    output?: Record<string, unknown> | null
    error_code?: string | null
  }>
}

export interface ChatMessage {
  id: string
  conversation_id: string
  role: 'user' | 'assistant'
  content: string
  attachments?: Array<{ type: string; id?: string; filename?: string }>
  execution_id?: string | null
  metadata?: {
    status?: string
    telemetry?: ExecutionTelemetry
    verification?: VerificationSummary
    citations?: RetrievedCitation[]
  }
  created_at?: string
}
