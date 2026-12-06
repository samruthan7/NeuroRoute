'use client'

import { useState } from 'react'
import dynamic from 'next/dynamic'
import { Download, X } from 'lucide-react'
import type { LiveExecutionTrace } from '@/lib/assistant-types'

const ExecutionGraphView = dynamic(
  () => import('./ExecutionGraphView').then((m) => m.ExecutionGraphView),
  { ssr: false, loading: () => <div className="nr-kv">Loading graph…</div> },
)

const fmtMs = (v: number | null | undefined) =>
  typeof v === 'number' ? `${(v / 1000).toFixed(2)} s` : 'Unavailable'

export function ExecutionInspector({
  trace,
  onClose,
}: {
  trace: LiveExecutionTrace | null
  onClose: () => void
}) {
  const [tab, setTab] = useState<'overview' | 'graph' | 'routing' | 'budget' | 'evidence'>('overview')

  function downloadLocalReport(kind: 'json' | 'markdown') {
    if (!trace) return
    const content =
      kind === 'json'
        ? JSON.stringify(trace, null, 2)
        : [
            `# NeuroRoute Execution ${trace.executionId}`,
            `- Status: ${trace.status}`,
            `- Task: ${trace.assessment?.task_category ?? 'N/A'} (${trace.assessment?.complexity_level ?? 'N/A'})`,
            `- Selected Model: ${trace.routing?.selected_model ?? 'None'} (${trace.routing?.selected_provider ?? 'N/A'})`,
            `- Policy: ${trace.routing?.policy_used ?? 'N/A'}`,
            `- Verification: ${trace.verification?.status ?? 'N/A'}`,
            `- Termination: ${trace.telemetry?.termination_reason ?? 'N/A'}`,
            `- Wall Time: ${fmtMs(trace.telemetry?.total_wall_ms)}`,
          ].join('\n')
    const blob = new Blob([content], {
      type: kind === 'json' ? 'application/json' : 'text/markdown',
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `neuroroute-${trace.executionId.slice(0, 8)}.${kind === 'json' ? 'json' : 'md'}`
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  return (
    <aside className="nr-inspector" aria-label="Execution inspector">
      <div className="nr-inspector-head">
        <div>
          <strong style={{ fontSize: '0.88rem' }}>Execution Inspector</strong>
          <div style={{ fontSize: '0.72rem', color: 'var(--nr-muted)' }}>
            {trace ? `${trace.status} · ${trace.executionId.slice(0, 8)}` : 'Select a response'}
          </div>
        </div>
        <div style={{ display: 'flex', gap: '0.25rem' }}>
          {trace && (
            <>
              <button
                type="button"
                className="nr-icon-btn"
                title="Export JSON report"
                onClick={() => downloadLocalReport('json')}
              >
                <Download size={13} /> JSON
              </button>
              <button
                type="button"
                className="nr-icon-btn"
                title="Export Markdown report"
                onClick={() => downloadLocalReport('markdown')}
              >
                MD
              </button>
            </>
          )}
          <button
            type="button"
            className="nr-icon-btn"
            aria-label="Close execution inspector"
            onClick={onClose}
          >
            <X size={15} />
          </button>
        </div>
      </div>

      <div className="nr-inspector-tabs" role="tablist">
        {(
          [
            ['overview', 'Timeline'],
            ['graph', 'Graph'],
            ['routing', 'Routing'],
            ['budget', 'Telemetry'],
            ['evidence', 'Verification'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            data-active={tab === id}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="nr-inspector-body">
        {!trace ? (
          <div className="nr-kv" style={{ color: 'var(--nr-muted)', fontSize: '0.84rem' }}>
            Ask a question or select any response’s execution pill to inspect live routing, DAG execution, candidate models, budgets, and verification.
          </div>
        ) : (
          <>
            {tab === 'overview' && (
              <>
                <div className="nr-kv-grid">
                  <div className="nr-kv">
                    <span>Task Category</span>
                    <strong>{trace.assessment?.task_category ?? 'Pending'}</strong>
                  </div>
                  <div className="nr-kv">
                    <span>Complexity (Heuristic)</span>
                    <strong>{trace.assessment?.complexity_level ?? 'Pending'}</strong>
                  </div>
                  <div className="nr-kv">
                    <span>Selected Model</span>
                    <strong>{trace.routing?.selected_model ?? 'Pending'}</strong>
                  </div>
                  <div className="nr-kv">
                    <span>Termination</span>
                    <strong>{trace.telemetry?.termination_reason ?? trace.status}</strong>
                  </div>
                </div>
                {trace.assessment?.recommended_strategy && (
                  <div className="nr-kv">
                    <span>Strategy</span>
                    <div style={{ fontSize: '0.8rem', marginTop: '0.2rem' }}>
                      {trace.assessment.recommended_strategy}
                    </div>
                  </div>
                )}
                {trace.escalations.length > 0 && (
                  <div className="nr-kv" style={{ borderColor: 'var(--nr-warn)' }}>
                    <span>Escalations ({trace.escalations.length})</span>
                    {trace.escalations.map((esc, idx) => (
                      <div key={idx} style={{ fontSize: '0.78rem', marginTop: '0.25rem' }}>
                        Rev {esc.revision}: {esc.trigger} → {esc.action} ({esc.from_component} →{' '}
                        {esc.to_component})
                      </div>
                    ))}
                  </div>
                )}
                <div style={{ display: 'grid', gap: '0.4rem' }}>
                  <div className="nr-section-label">Live Event Timeline</div>
                  {trace.events.map((ev) => (
                    <div
                      key={ev.sequence}
                      style={{
                        borderLeft: '2px solid var(--nr-border)',
                        paddingLeft: '0.55rem',
                        fontSize: '0.77rem',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '0.4rem' }}>
                        <strong>
                          #{ev.sequence} {ev.kind}
                        </strong>
                        <span style={{ color: 'var(--nr-muted)' }}>
                          {new Date(ev.timestamp).toLocaleTimeString()}
                        </span>
                      </div>
                      {ev.node_id && (
                        <span style={{ color: 'var(--nr-accent)', fontFamily: 'var(--nr-mono)' }}>
                          node: {ev.node_id}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </>
            )}

            {tab === 'graph' &&
              (trace.graph ? (
                <ExecutionGraphView graph={trace.graph} />
              ) : (
                <div className="nr-kv">Graph not compiled yet.</div>
              ))}

            {tab === 'routing' &&
              (trace.routing ? (
                <>
                  <div className="nr-kv-grid">
                    <div className="nr-kv">
                      <span>Policy</span>
                      <strong>{trace.routing.policy_used}</strong>
                    </div>
                    <div className="nr-kv">
                      <span>Trained ML Estimators</span>
                      <strong>
                        {trace.routing.trained_estimator_participated
                          ? trace.routing.trained_estimator_version ?? 'Active'
                          : 'Unavailable'}
                      </strong>
                    </div>
                  </div>
                  <div className="nr-kv">
                    <span>Decision Explanation</span>
                    <div style={{ fontSize: '0.8rem', marginTop: '0.2rem' }}>
                      {trace.routing.explanation}
                    </div>
                  </div>
                  <div style={{ display: 'grid', gap: '0.45rem' }}>
                    <div className="nr-section-label">Candidate Components Evaluated</div>
                    {trace.routing.candidates.map((cand) => (
                      <div
                        key={cand.component_id}
                        className="nr-kv"
                        style={{
                          borderColor: cand.selected ? 'var(--nr-accent)' : 'var(--nr-border)',
                        }}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                          <strong>
                            {cand.component_id} {cand.selected ? '✓ Selected' : ''}
                          </strong>
                          <span style={{ fontSize: '0.72rem' }}>
                            {cand.provider} · {cand.tier}
                          </span>
                        </div>
                        <div style={{ fontSize: '0.75rem', color: 'var(--nr-muted)', marginTop: '0.2rem' }}>
                          Model: {cand.model_name ?? 'N/A'} · Circuit: {cand.health_state}
                        </div>
                        <div style={{ fontSize: '0.75rem', color: 'var(--nr-muted)' }}>
                          ML Correctness:{' '}
                          {cand.predicted_correctness != null
                            ? `${(cand.predicted_correctness * 100).toFixed(1)}% (${cand.prediction_scope})`
                            : cand.prediction_scope === 'original_qwen_reference_only'
                              ? 'Unavailable (Phase 2B estimator scoped to Qwen 1.5B/7B only)'
                              : 'Unavailable'}
                        </div>
                        {cand.rejection_reasons.length > 0 && (
                          <div style={{ fontSize: '0.73rem', color: 'var(--nr-warn)', marginTop: '0.2rem' }}>
                            {cand.rejection_reasons.join(', ')}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <div className="nr-kv">Routing data unavailable.</div>
              ))}

            {tab === 'budget' && (
              <>
                <div className="nr-kv-grid">
                  <div className="nr-kv">
                    <span>Total Wall Time</span>
                    <strong>{fmtMs(trace.telemetry?.total_wall_ms)}</strong>
                  </div>
                  <div className="nr-kv">
                    <span>Time to First Token</span>
                    <strong>{fmtMs(trace.telemetry?.ttft_ms)}</strong>
                  </div>
                  <div className="nr-kv">
                    <span>Model Load Time</span>
                    <strong>{fmtMs(trace.telemetry?.load_ms)}</strong>
                  </div>
                  <div className="nr-kv">
                    <span>Generation Time</span>
                    <strong>{fmtMs(trace.telemetry?.generation_ms)}</strong>
                  </div>
                  <div className="nr-kv">
                    <span>Input Tokens</span>
                    <strong>{trace.telemetry?.input_tokens ?? 'Unavailable'}</strong>
                  </div>
                  <div className="nr-kv">
                    <span>Output Tokens</span>
                    <strong>{trace.telemetry?.output_tokens ?? 'Unavailable'}</strong>
                  </div>
                  <div className="nr-kv">
                    <span>Strong Model Calls</span>
                    <strong>{trace.telemetry?.strong_model_calls ?? 0}</strong>
                  </div>
                  <div className="nr-kv">
                    <span>Provider Cost</span>
                    <strong>
                      {trace.telemetry?.cost_usd != null
                        ? `$${trace.telemetry.cost_usd.toFixed(5)}`
                        : 'Unavailable'}
                    </strong>
                  </div>
                </div>
                {trace.budget && (
                  <div className="nr-kv">
                    <span>Allocated Budget ({trace.budget.mode})</span>
                    <div style={{ fontSize: '0.78rem', color: 'var(--nr-muted)', marginTop: '0.25rem' }}>
                      Max wall: {(trace.budget.max_wall_ms / 1000).toFixed(0)}s · Max output tokens:{' '}
                      {trace.budget.max_output_tokens} · Max calls: {trace.budget.max_model_calls} · Max
                      escalations: {trace.budget.max_escalations}
                    </div>
                  </div>
                )}
              </>
            )}

            {tab === 'evidence' && (
              <>
                <div className="nr-kv-grid">
                  <div className="nr-kv">
                    <span>Verification Status</span>
                    <strong>{trace.verification?.status ?? 'not_independently_verified'}</strong>
                  </div>
                  <div className="nr-kv">
                    <span>Calibrated Answer Confidence</span>
                    <strong>Unavailable</strong>
                  </div>
                </div>
                {trace.verification?.explanation && (
                  <div className="nr-kv">
                    <span>Assessment</span>
                    <div style={{ fontSize: '0.8rem', marginTop: '0.2rem' }}>
                      {trace.verification.explanation}
                    </div>
                  </div>
                )}
                {trace.verification?.findings && trace.verification.findings.length > 0 && (
                  <div style={{ display: 'grid', gap: '0.4rem' }}>
                    <div className="nr-section-label">Verification Checks</div>
                    {trace.verification.findings.map((f, idx) => (
                      <div key={idx} className="nr-kv">
                        <strong>
                          {f.verifier}: {f.status}
                        </strong>
                        <span style={{ fontSize: '0.76rem' }}>
                          {f.reason} ({f.wall_ms.toFixed(1)} ms)
                        </span>
                      </div>
                    ))}
                  </div>
                )}
                {trace.toolResults.length > 0 && (
                  <div style={{ display: 'grid', gap: '0.4rem' }}>
                    <div className="nr-section-label">Deterministic Tools Invoked</div>
                    {trace.toolResults.map((t, idx) => (
                      <div key={idx} className="nr-kv">
                        <strong>
                          {t.tool_id} · {t.status}
                        </strong>
                        <span style={{ fontSize: '0.76rem' }}>{t.summary || t.error_code}</span>
                      </div>
                    ))}
                  </div>
                )}
                {trace.citations.length > 0 && (
                  <div style={{ display: 'grid', gap: '0.4rem' }}>
                    <div className="nr-section-label">Cited Excerpts</div>
                    {trace.citations.map((c) => (
                      <div key={c.chunk_id} className="nr-kv">
                        <strong>
                          {c.source} ·{' '}
                          {c.similarity != null
                            ? `cosine ${c.similarity.toFixed(3)}`
                            : c.retrieval_method}
                        </strong>
                        <div style={{ fontSize: '0.76rem', color: 'var(--nr-muted)', marginTop: '0.2rem' }}>
                          {c.excerpt}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </>
        )}
      </div>
    </aside>
  )
}
