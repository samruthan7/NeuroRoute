'use client'

import { useState } from 'react'
import dynamic from 'next/dynamic'
import { Activity, ChevronDown, ChevronRight, GitBranch } from 'lucide-react'
import type {
  ExecutionTelemetry,
  LiveExecutionTrace,
  VerificationSummary,
} from '@/lib/assistant-types'
import {
  deriveSevenDecisions,
  deriveSixStages,
  formatEscalationKind,
  formatModelLabel,
  formatVerificationLabel,
} from '@/lib/model-labels'

const ExecutionGraphView = dynamic(
  () => import('./ExecutionGraphView').then((m) => m.ExecutionGraphView),
  { ssr: false, loading: () => <div className="nr-kv">Loading computational graph…</div> },
)

const fmtDuration = (ms: number | null | undefined) =>
  typeof ms === 'number' && Number.isFinite(ms)
    ? ms >= 1000
      ? `${(ms / 1000).toFixed(2)}s`
      : `${ms.toFixed(0)}ms`
    : '—'

export function InlineExecutionPanel({
  executionId,
  trace,
  telemetry,
  verification,
  isStreaming,
  onEnsureTrace,
  onOpenInspector,
}: {
  executionId: string
  trace?: LiveExecutionTrace
  telemetry?: ExecutionTelemetry
  verification?: VerificationSummary
  isStreaming: boolean
  onEnsureTrace?: (execId: string) => Promise<void> | void
  onOpenInspector: (execId: string) => void
}) {
  const [userToggled, setUserToggled] = useState<boolean | null>(null)
  const [subTab, setSubTab] = useState<'pipeline' | 'graph' | 'decisions' | 'routing'>('pipeline')

  const expanded = userToggled !== null ? userToggled : isStreaming
  const tel = telemetry ?? trace?.telemetry
  const ver = verification ?? trace?.verification
  const escalations = trace?.escalations ?? []

  const initialModel = trace?.routing?.selected_model ?? tel?.models_used?.[0] ?? null
  const finalModel =
    tel?.models_used && tel.models_used.length > 0
      ? tel.models_used[tel.models_used.length - 1]
      : initialModel
  const modelSwitches = Math.max(
    escalations.filter((e) => e.from_component !== e.to_component).length,
    tel?.models_used && tel.models_used.length > 1 ? tel.models_used.length - 1 : 0,
  )

  const stages = deriveSixStages(trace, tel, ver, isStreaming)
  const decisions = deriveSevenDecisions(trace, tel, ver)

  const toggleExpand = () => {
    const next = !expanded
    setUserToggled(next)
    if (next && !trace && onEnsureTrace) {
      void onEnsureTrace(executionId)
    }
  }

  return (
    <div className="nr-inline-exec" data-expanded={expanded}>
      <div className="nr-inline-exec-bar">
        <button
          type="button"
          className="nr-exec-pill"
          onClick={toggleExpand}
          aria-expanded={expanded}
        >
          {expanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
          <Activity size={13} />
          <span>
            {isStreaming && !finalModel
              ? 'Routing…'
              : finalModel
                ? formatModelLabel(finalModel)
                : tel?.tools_used?.length
                  ? tel.tools_used.map(formatModelLabel).join(', ')
                  : 'Execution'}
          </span>
          <span>·</span>
          <span>{formatVerificationLabel(ver?.status, ver?.findings ?? [])}</span>
          {modelSwitches > 0 && (
            <>
              <span>·</span>
              <span style={{ color: 'var(--nr-warn)', fontWeight: 600 }}>
                {modelSwitches} switch{modelSwitches > 1 ? 'es' : ''}
              </span>
            </>
          )}
          {typeof tel?.total_wall_ms === 'number' && (
            <>
              <span>·</span>
              <span>{fmtDuration(tel.total_wall_ms)}</span>
            </>
          )}
          {typeof tel?.output_tokens === 'number' && (
            <>
              <span>·</span>
              <span>{tel.output_tokens} tok</span>
            </>
          )}
        </button>

        <button
          type="button"
          className="nr-icon-btn"
          style={{ minHeight: '1.65rem', padding: '0.15rem 0.5rem', fontSize: '0.72rem' }}
          onClick={() => onOpenInspector(executionId)}
          title="Open full Execution Inspector"
        >
          <GitBranch size={12} />
          <span>Inspector</span>
        </button>
      </div>

      {expanded && (
        <div className="nr-inline-exec-body">
          <div className="nr-inline-tabs" role="tablist" aria-label="Inline execution details">
            {(
              [
                ['pipeline', 'Pipeline (6)'],
                ['graph', 'Graph DAG'],
                ['decisions', '7 Decisions'],
                ['routing', 'Routing & Models'],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={subTab === id}
                data-active={subTab === id}
                onClick={() => setSubTab(id)}
              >
                {label}
              </button>
            ))}
          </div>

          {subTab === 'pipeline' && (
            <div className="nr-stage-strip">
              {stages.map((st) => (
                <div key={st.id} className="nr-stage-item" data-state={st.state}>
                  <div className="nr-stage-head">
                    <strong>{st.label}</strong>
                    <span className="nr-stage-badge" data-state={st.state}>
                      {st.state}
                    </span>
                  </div>
                  <div className="nr-stage-meta">
                    <span>{st.detail ?? '—'}</span>
                    <span>{fmtDuration(st.durationMs)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}

          {subTab === 'graph' &&
            (trace?.graph ? (
              <ExecutionGraphView graph={trace.graph} />
            ) : (
              <div className="nr-kv" style={{ fontSize: '0.78rem' }}>
                {isStreaming ? 'Compiling computational graph…' : 'Loading graph trace…'}
              </div>
            ))}

          {subTab === 'decisions' && (
            <div className="nr-decisions-grid">
              {decisions.map((item) => (
                <div key={item.question} className="nr-kv">
                  <span>{item.question}</span>
                  <strong>{item.answer}</strong>
                </div>
              ))}
            </div>
          )}

          {subTab === 'routing' && (
            <div style={{ display: 'grid', gap: '0.5rem' }}>
              <div className="nr-kv-grid">
                <div className="nr-kv">
                  <span>Initially Selected Model</span>
                  <strong>{formatModelLabel(initialModel)}</strong>
                </div>
                <div className="nr-kv">
                  <span>Final Responding Model</span>
                  <strong>{formatModelLabel(finalModel)}</strong>
                </div>
                <div className="nr-kv">
                  <span>Models Executed</span>
                  <strong>
                    {tel?.models_used?.length
                      ? tel.models_used.map(formatModelLabel).join(' → ')
                      : 'None'}
                  </strong>
                </div>
                <div className="nr-kv">
                  <span>Model Switches</span>
                  <strong>{modelSwitches}</strong>
                </div>
                <div className="nr-kv">
                  <span>Model Latency / TTFT</span>
                  <strong>
                    {fmtDuration(tel?.generation_ms)} / {fmtDuration(tel?.ttft_ms)}
                  </strong>
                </div>
                <div className="nr-kv">
                  <span>Tokens (In / Out)</span>
                  <strong>
                    {tel?.input_tokens ?? '—'} / {tel?.output_tokens ?? '—'}
                  </strong>
                </div>
                <div className="nr-kv">
                  <span>Calibrated Answer Confidence</span>
                  <strong>
                    {typeof ver?.calibrated_answer_confidence === 'number'
                      ? `${(ver.calibrated_answer_confidence * 100).toFixed(1)}%`
                      : 'Unavailable'}
                  </strong>
                </div>
                <div className="nr-kv">
                  <span>Budget Consumed</span>
                  <strong>
                    {trace?.budget
                      ? `${trace.budget.consumed_model_calls}/${trace.budget.max_model_calls} calls · ${trace.budget.consumed_output_tokens}/${trace.budget.max_output_tokens} tok`
                      : fmtDuration(tel?.total_wall_ms)}
                  </strong>
                </div>
              </div>

              {trace?.routing && (
                <div className="nr-kv">
                  <span>Selection Reason &amp; Estimators</span>
                  <div style={{ fontSize: '0.77rem', marginTop: '0.2rem' }}>
                    {trace.routing.explanation}
                    {trace.routing.trained_estimator_participated && (
                      <div style={{ color: 'var(--nr-muted)', marginTop: '0.15rem' }}>
                        Trained estimator ({trace.routing.trained_estimator_version ?? 'phase2b-models-v1'}):{' '}
                        {trace.routing.candidates[0]?.prediction_scope === 'original_qwen_reference_only'
                          ? 'Qwen reference-only signal (not calibrated for Cloudflare models)'
                          : 'Calibrated score'}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {escalations.length > 0 && (
                <div className="nr-kv" style={{ borderColor: 'var(--nr-warn)' }}>
                  <span>Escalation / Fallback Reason</span>
                  {escalations.map((esc, idx) => (
                    <div key={idx} style={{ fontSize: '0.77rem', marginTop: '0.2rem' }}>
                      <strong>{formatEscalationKind(esc)}</strong> ({esc.trigger}):{' '}
                      {formatModelLabel(esc.from_component)} → {formatModelLabel(esc.to_component)}
                    </div>
                  ))}
                </div>
              )}

              {trace?.routing && trace.routing.candidates.length > 0 && (
                <details style={{ fontSize: '0.75rem', color: 'var(--nr-muted)' }}>
                  <summary style={{ cursor: 'pointer', fontWeight: 600 }}>
                    Technical identifiers &amp; candidate evaluations ({trace.routing.candidates.length})
                  </summary>
                  <div style={{ display: 'grid', gap: '0.25rem', marginTop: '0.35rem' }}>
                    {trace.routing.candidates.map((c) => (
                      <div key={c.component_id} className="nr-kv" style={{ padding: '0.35rem 0.5rem' }}>
                        <strong>
                          {c.selected ? '✓ ' : ''}
                          {c.component_id}
                        </strong>{' '}
                        ({c.provider} / {c.model_name ?? 'tool'}) ·{' '}
                        {c.predicted_correctness != null
                          ? `ref p=${(c.predicted_correctness * 100).toFixed(1)}% (${c.prediction_scope})`
                          : 'no ref score'}
                        {c.rejection_reasons.length > 0 && ` · rejected: ${c.rejection_reasons.join(', ')}`}
                      </div>
                    ))}
                  </div>
                </details>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
