'use client'

import { useEffect, useState } from 'react'
import { SubpageHeader } from '@/components/assistant/SubpageHeader'
import type { AssistantStatus } from '@/lib/assistant-types'
import recorded from '../../../artifacts/phase5a/results-v1/summary.json'

interface OwnerAnalytics {
  scope: string
  total_executions: number
  statuses: Record<string, number>
  task_categories: Record<string, number>
  complexities: Record<string, number>
  model_utilization: Record<string, number>
  routing_policies: Record<string, number>
  verification_outcomes: Record<string, number>
  tool_usage: Record<string, number>
  escalation_count: number
  escalation_rate: number
  mean_latency_ms: number | null
  p95_latency_ms: number | null
  total_input_tokens: number
  total_output_tokens: number
}

function BreakdownList({
  title,
  data,
}: {
  title: string
  data: Record<string, number>
}) {
  const entries = Object.entries(data)
  const max = Math.max(1, ...entries.map(([, v]) => v))
  return (
    <div className="nr-kv" style={{ padding: '0.85rem', display: 'grid', gap: '0.5rem' }}>
      <strong>{title}</strong>
      {entries.length === 0 ? (
        <span style={{ color: 'var(--nr-muted)', fontSize: '0.82rem' }}>No observations yet.</span>
      ) : (
        entries.map(([k, v]) => (
          <div key={k} style={{ display: 'grid', gap: '0.2rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem' }}>
              <span>{k}</span>
              <strong>{v}</strong>
            </div>
            <progress max={max} value={v} style={{ width: '100%', height: '0.42rem' }} />
          </div>
        ))
      )}
    </div>
  )
}

export default function AnalyticsPage() {
  const [analytics, setAnalytics] = useState<OwnerAnalytics | null>(null)
  const [status, setStatus] = useState<AssistantStatus | null>(null)

  useEffect(() => {
    void fetch('/api/assistant/analytics', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d && setAnalytics(d as OwnerAnalytics))
    void fetch('/api/assistant/status', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d && setStatus(d as AssistantStatus))
  }, [])

  return (
    <div className="nr-app">
      <SubpageHeader />
      <main className="nr-subpage">
        <div>
          <div className="eyebrow">Telemetry &amp; Provider Health</div>
          <h1 style={{ fontSize: '1.8rem', marginTop: '0.25rem' }}>Performance Analytics</h1>
          <p style={{ color: 'var(--nr-muted)', fontSize: '0.9rem' }}>
            Separates your live session telemetry from historical Phase 5A benchmark results.
          </p>
        </div>

        <section style={{ display: 'grid', gap: '0.85rem' }}>
          <h2 style={{ fontSize: '1.15rem' }}>1. Live Session Telemetry (Owner-Scoped)</h2>
          <div className="nr-kv-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
            <div className="nr-kv">
              <span>Executions</span>
              <strong>{analytics?.total_executions ?? 0}</strong>
            </div>
            <div className="nr-kv">
              <span>Mean Latency</span>
              <strong>
                {analytics?.mean_latency_ms != null
                  ? `${(analytics.mean_latency_ms / 1000).toFixed(2)} s`
                  : 'Unavailable'}
              </strong>
            </div>
            <div className="nr-kv">
              <span>P95 Latency</span>
              <strong>
                {analytics?.p95_latency_ms != null
                  ? `${(analytics.p95_latency_ms / 1000).toFixed(2)} s`
                  : 'Unavailable'}
              </strong>
            </div>
            <div className="nr-kv">
              <span>Escalation Rate</span>
              <strong>
                {analytics ? `${(analytics.escalation_rate * 100).toFixed(1)}%` : '0.0%'}
              </strong>
            </div>
            <div className="nr-kv">
              <span>Observed Tokens (In / Out)</span>
              <strong>
                {analytics?.total_input_tokens ?? 0} / {analytics?.total_output_tokens ?? 0}
              </strong>
            </div>
          </div>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
              gap: '0.8rem',
            }}
          >
            <BreakdownList title="Model Utilization" data={analytics?.model_utilization ?? {}} />
            <BreakdownList title="Task Categories" data={analytics?.task_categories ?? {}} />
            <BreakdownList title="Complexity Distribution" data={analytics?.complexities ?? {}} />
            <BreakdownList title="Verification Outcomes" data={analytics?.verification_outcomes ?? {}} />
            <BreakdownList title="Routing Policies" data={analytics?.routing_policies ?? {}} />
            <BreakdownList title="Tool Usage" data={analytics?.tool_usage ?? {}} />
          </div>
        </section>

        <section style={{ display: 'grid', gap: '0.85rem' }}>
          <h2 style={{ fontSize: '1.15rem' }}>2. Live Provider Health &amp; Circuit Breakers</h2>
          <div className="nr-kv" style={{ padding: '0.85rem', overflowX: 'auto' }}>
            {status?.provider_health?.length ? (
              <table>
                <thead>
                  <tr>
                    <th>Provider</th>
                    <th>Component</th>
                    <th>Circuit</th>
                    <th>Recent Requests</th>
                    <th>Error Rate</th>
                    <th>429 Hits</th>
                    <th>Avg Latency</th>
                  </tr>
                </thead>
                <tbody>
                  {status.provider_health.map((h) => (
                    <tr key={`${h.provider}:${h.model_id}`}>
                      <td>{h.provider}</td>
                      <td>{h.model_id}</td>
                      <td>{h.circuit_state}</td>
                      <td>{h.recent_requests}</td>
                      <td>{(h.error_rate * 100).toFixed(1)}%</td>
                      <td>{h.rate_limit_hits}</td>
                      <td>
                        {h.avg_latency_ms != null ? `${h.avg_latency_ms.toFixed(0)} ms` : 'Unavailable'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p style={{ color: 'var(--nr-muted)', fontSize: '0.86rem' }}>
                No provider requests recorded since process start.
              </p>
            )}
          </div>
        </section>

        <section style={{ display: 'grid', gap: '0.85rem' }}>
          <h2 style={{ fontSize: '1.15rem' }}>
            3. Historical Phase 5A Held-Out Measurements (Frozen Reference)
          </h2>
          <div className="nr-kv" style={{ padding: '0.85rem', overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Policy</th>
                  <th>Accuracy</th>
                  <th>Coverage</th>
                  <th>Mean Latency</th>
                  <th>Strong Calls</th>
                </tr>
              </thead>
              <tbody>
                {(['A', 'B', 'C', 'D', 'E'] as const).map((k) => {
                  const row = recorded.policies[k]
                  return (
                    <tr key={k}>
                      <td>Policy {k}</td>
                      <td>{(row.overall_accuracy * 100).toFixed(1)}%</td>
                      <td>{(row.answer_coverage * 100).toFixed(1)}%</td>
                      <td>{(row.all_submission_latency_ms.mean / 1000).toFixed(2)} s</td>
                      <td>{row.strong_calls}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </section>
      </main>
    </div>
  )
}
