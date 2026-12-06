import type {
  EscalationRecord,
  ExecutionTelemetry,
  LiveExecutionTrace,
  VerificationSummary,
} from './assistant-types'

const COMPONENT_LABELS: Record<string, string> = {
  'cloud-fast-cf': 'Llama 3.1 8B — Fast model',
  'cloud-strong-cf': 'Llama 3.3 70B — Strong model',
  'cloud-vision-cf': 'Llama 3.2 11B Vision',
  'cloud-audio-cf': 'Whisper — Audio transcription',
  'cloud-embed-cf': 'BGE Small — Embedding model',
  '@cf/meta/llama-3.1-8b-instruct-fast': 'Llama 3.1 8B — Fast model',
  'cloudflare:@cf/meta/llama-3.1-8b-instruct-fast': 'Llama 3.1 8B — Fast model',
  '@cf/meta/llama-3.3-70b-instruct-fp8-fast': 'Llama 3.3 70B — Strong model',
  'cloudflare:@cf/meta/llama-3.3-70b-instruct-fp8-fast': 'Llama 3.3 70B — Strong model',
  '@cf/baai/bge-small-en-v1.5': 'BGE Small — Embedding model',
  'cloudflare:@cf/baai/bge-small-en-v1.5': 'BGE Small — Embedding model',
  '@cf/openai/whisper': 'Whisper — Audio transcription',
  'cloudflare:@cf/openai/whisper': 'Whisper — Audio transcription',
  'qwen2.5:1.5b': 'Qwen 2.5 1.5B — Local fast',
  'qwen2.5:7b': 'Qwen 2.5 7B — Local strong',
  'all-minilm:l6-v2': 'MiniLM — Local embedding',
  sympy: 'SymPy — Symbolic computation',
  calculator: 'Calculator — Exact arithmetic',
  unit_converter: 'Unit Converter — Deterministic',
  structured_data: 'Structured Data — CSV/JSON',
  datetime_calc: 'Date & Time — Deterministic',
  pgvector: 'pgvector — Semantic retrieval',
  web_search: 'Web Search — Authorized',
  input_analyzer: 'Input Analyzer',
  complexity_estimator: 'Complexity & ML Router',
  verifier: 'Verification Engine',
  response_synthesizer: 'Final Response',
}

export function formatModelLabel(raw: string | null | undefined): string {
  if (!raw) return 'Pending'
  if (COMPONENT_LABELS[raw]) return COMPONENT_LABELS[raw]
  const stripped = raw.includes(':') ? raw.split(':').slice(1).join(':') : raw
  if (COMPONENT_LABELS[stripped]) return COMPONENT_LABELS[stripped]
  return raw
}

export function formatVerificationLabel(
  status: string | null | undefined,
  findings: VerificationSummary['findings'] = [],
): string {
  switch (status) {
    case 'exact_verified':
      return 'Exact mathematical verification'
    case 'evidence_supported': {
      const hasNli = findings.some((f) => f.verifier === 'evidence-nli' && f.status === 'verified')
      if (hasNli) return 'Evidence-supported result'
      const hasOverlap = findings.some((f) => f.verifier === 'citation-lexical-overlap')
      return hasOverlap ? 'Citation overlap check' : 'Evidence-supported result'
    }
    case 'verification_inconclusive':
      return 'Inconclusive verification'
    case 'verification_failed':
      return 'Verification failed'
    case 'insufficient_evidence':
      return 'Abstention'
    case 'not_independently_verified':
    default:
      return 'Unverified result'
  }
}

export function formatEscalationKind(esc: EscalationRecord): string {
  if (esc.action === 'provider_fallback') return 'Provider-error fallback'
  if (esc.action === 'larger_model') return 'Stronger-model escalation'
  if (esc.action === 'symbolic_correction') return 'Symbolic correction'
  if (esc.action === 'additional_retrieval') return 'Additional retrieval'
  return esc.action.replaceAll('_', ' ')
}

export type PipelineStageState =
  | 'pending'
  | 'running'
  | 'completed'
  | 'skipped'
  | 'failed'
  | 'cancelled'

export interface PipelineStage {
  id: string
  label: string
  state: PipelineStageState
  durationMs: number | null
  detail: string | null
}

function eventDeltaMs(
  trace: LiveExecutionTrace | undefined,
  startKinds: string[],
  endKinds: string[],
): number | null {
  if (!trace) return null
  const startEv = trace.events.find((e) => startKinds.includes(e.kind))
  const endEv = [...trace.events].reverse().find((e) => endKinds.includes(e.kind))
  if (!startEv || !endEv) return null
  const delta = Date.parse(endEv.timestamp) - Date.parse(startEv.timestamp)
  return Number.isFinite(delta) && delta >= 0 ? delta : null
}

export function deriveSixStages(
  trace: LiveExecutionTrace | undefined,
  telemetry: ExecutionTelemetry | undefined,
  verification: VerificationSummary | undefined,
  isStreaming: boolean,
): PipelineStage[] {
  const kinds = new Set(trace?.events.map((e) => e.kind) ?? [])
  const status = trace?.status ?? (isStreaming ? 'running' : 'completed')
  const cancelled = status === 'cancelled'
  const failed = status === 'failed'
  const previewOnly = telemetry?.termination_reason === 'preview_only'

  const hasAnalyze = kinds.has('input.analyzed') || Boolean(trace?.assessment)
  const hasComplexity = kinds.has('complexity.estimated') || Boolean(trace?.assessment)
  const hasGraph = kinds.has('graph.compiled') || Boolean(trace?.graph)
  const hasExecDone =
    kinds.has('execution.completed') ||
    kinds.has('execution.abstained') ||
    kinds.has('execution.failed') ||
    kinds.has('execution.cancelled') ||
    (!isStreaming && Boolean(telemetry))
  const hasVerify =
    kinds.has('verification.completed') || Boolean(verification && verification.status !== 'not_independently_verified')
  const hasVerifyStart = kinds.has('verification.started')
  const hasEsc = kinds.has('escalation.triggered') || (trace?.escalations?.length ?? 0) > 0

  const stage1State: PipelineStageState = hasAnalyze
    ? 'completed'
    : cancelled
      ? 'cancelled'
      : isStreaming
        ? 'running'
        : 'pending'

  const stage2State: PipelineStageState = hasComplexity
    ? 'completed'
    : cancelled
      ? 'cancelled'
      : hasAnalyze && isStreaming
        ? 'running'
        : 'pending'

  const stage3State: PipelineStageState = hasGraph
    ? 'completed'
    : cancelled
      ? 'cancelled'
      : hasComplexity && isStreaming
        ? 'running'
        : 'pending'

  const stage4State: PipelineStageState = previewOnly
    ? 'skipped'
    : cancelled
      ? 'cancelled'
      : failed && !(telemetry?.models_used?.length || telemetry?.tools_used?.length)
        ? 'failed'
        : hasExecDone
          ? 'completed'
          : hasGraph && isStreaming
            ? 'running'
            : 'pending'

  const stage5State: PipelineStageState = previewOnly
    ? 'skipped'
    : cancelled
      ? 'cancelled'
      : hasVerify
        ? verification?.status === 'verification_failed'
          ? 'failed'
          : 'completed'
        : hasVerifyStart && isStreaming
          ? 'running'
          : hasExecDone
            ? verification?.status === 'not_independently_verified'
              ? 'skipped'
              : 'completed'
            : 'pending'

  const stage6State: PipelineStageState = cancelled
    ? 'cancelled'
    : failed
      ? 'failed'
      : hasEsc
        ? 'completed'
        : hasExecDone
          ? 'completed'
          : 'pending'

  const graphNodes = trace?.graph?.nodes ?? []
  const nodeMs = (nodeId: string) =>
    graphNodes.find((n) => n.id === nodeId && typeof n.wall_ms === 'number')?.wall_ms ?? null

  return [
    {
      id: 'input',
      label: '1. Input Analysis',
      state: stage1State,
      durationMs: eventDeltaMs(trace, ['execution.accepted'], ['input.analyzed']),
      detail: trace?.assessment ? `${trace.assessment.task_category}` : null,
    },
    {
      id: 'complexity',
      label: '2. Complexity Estimation',
      state: stage2State,
      durationMs: eventDeltaMs(trace, ['input.analyzed'], ['complexity.estimated']),
      detail: trace?.assessment ? `${trace.assessment.complexity_level}` : null,
    },
    {
      id: 'graph',
      label: '3. Model & Tool Graph',
      state: stage3State,
      durationMs: eventDeltaMs(trace, ['complexity.estimated'], ['graph.compiled']),
      detail: trace?.graph ? `${trace.graph.nodes.length} nodes (rev ${trace.graph.revision})` : null,
    },
    {
      id: 'execute',
      label: '4. Execution',
      state: stage4State,
      durationMs:
        telemetry?.generation_ms ??
        nodeMs('generate') ??
        eventDeltaMs(trace, ['graph.compiled'], ['verification.started', 'execution.completed', 'execution.abstained', 'execution.failed']),
      detail: telemetry?.models_used?.length
        ? formatModelLabel(telemetry.models_used[telemetry.models_used.length - 1])
        : previewOnly
          ? 'Preview only'
          : null,
    },
    {
      id: 'verify',
      label: '5. Confidence & Verification',
      state: stage5State,
      durationMs: verification?.wall_ms ?? telemetry?.verification_ms ?? null,
      detail: verification ? formatVerificationLabel(verification.status, verification.findings) : null,
    },
    {
      id: 'terminate',
      label: '6. Escalation or Termination',
      state: stage6State,
      durationMs: telemetry?.total_wall_ms ?? null,
      detail: telemetry?.termination_reason?.replaceAll('_', ' ') ?? (hasEsc ? `${trace?.escalations.length} switch(es)` : null),
    },
  ]
}

export interface CoreDecisionItem {
  question: string
  answer: string
}

export function deriveSevenDecisions(
  trace: LiveExecutionTrace | undefined,
  telemetry: ExecutionTelemetry | undefined,
  verification: VerificationSummary | undefined,
): CoreDecisionItem[] {
  const a = trace?.assessment
  const r = trace?.routing
  const b = trace?.budget
  const tools =
    a?.required_capabilities
      ?.filter((c) => c.startsWith('tool:'))
      .map((c) => formatModelLabel(c.slice(5))) ?? []
  const modalities = a?.modalities ?? ['text']
  const mediaNeeded = modalities.filter((m) => m !== 'text')

  return [
    {
      question: '1. Which model should run?',
      answer: r?.selected_model
        ? `${formatModelLabel(r.selected_model)} (${r.policy_used})`
        : 'Pending routing',
    },
    {
      question: '2. Is retrieval necessary?',
      answer: a
        ? a.requires_retrieval
          ? 'Yes — attached documents scoped via pgvector retrieval'
          : 'No — no document context attached'
        : 'Pending',
    },
    {
      question: '3. Is vision or audio processing required?',
      answer: a
        ? mediaNeeded.length > 0
          ? `Yes — ${mediaNeeded.join(', ')}`
          : 'No — text-only input'
        : 'Pending',
    },
    {
      question: '4. Should an external tool be invoked?',
      answer: a
        ? tools.length > 0
          ? `Yes — ${tools.join(', ')}`
          : 'No deterministic tools triggered'
        : 'Pending',
    },
    {
      question: '5. Should another model verify the result?',
      answer: a
        ? a.requires_verification
          ? `Yes — ${formatVerificationLabel(verification?.status, verification?.findings ?? [])}`
          : 'No — skipped in fast/low-complexity mode'
        : 'Pending',
    },
    {
      question: '6. How much computational budget should be allocated?',
      answer: b
        ? `${(b.max_wall_ms / 1000).toFixed(0)}s max · ${b.max_output_tokens} out tok · ${b.max_model_calls} model calls · ${b.max_escalations} escalation(s)`
        : 'Pending',
    },
    {
      question: '7. When should the system terminate?',
      answer:
        telemetry?.termination_reason?.replaceAll('_', ' ') ??
        'Upon verified completion, budget cap, abstention, or cancellation',
    },
  ]
}
