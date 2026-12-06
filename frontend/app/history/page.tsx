'use client'

import { useCallback, useEffect, useState } from 'react'
import { Download, Search } from 'lucide-react'
import { SubpageHeader } from '@/components/assistant/SubpageHeader'
import { ExecutionInspector } from '@/components/assistant/ExecutionInspector'
import type { LiveExecutionTrace } from '@/lib/assistant-types'

interface ExecutionRow {
  id: string
  status: string
  mode: string
  task_category: string
  complexity: string
  prompt_preview: string
  answer_preview: string
  selected_model: string | null
  policy_used: string | null
  verification_status: string | null
  escalation_count: number | null
  total_wall_ms: number | null
  output_tokens: number | null
  termination_reason: string | null
  created_at: string
}

export default function HistoryPage() {
  const [rows, setRows] = useState<ExecutionRow[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [verification, setVerification] = useState('')
  const [escalated, setEscalated] = useState('')
  const [sortBy, setSortBy] = useState<'recent' | 'duration_desc' | 'duration_asc'>('recent')
  const [selectedTrace, setSelectedTrace] = useState<LiveExecutionTrace | null>(null)

  const fetchRows = useCallback(async () => {
    const params = new URLSearchParams()
    if (search.trim()) params.set('search', search.trim())
    if (category) params.set('category', category)
    if (verification) params.set('verification', verification)
    if (escalated) params.set('escalated', escalated)
    params.set('sort_by', sortBy)
    try {
      const res = await fetch(`/api/assistant/executions?${params.toString()}`, {
        cache: 'no-store',
      })
      if (res.ok) setRows((await res.json()) as ExecutionRow[])
    } finally {
      setLoading(false)
    }
  }, [search, category, verification, escalated, sortBy])

  useEffect(() => {
    let active = true
    const params = new URLSearchParams()
    if (search.trim()) params.set('search', search.trim())
    if (category) params.set('category', category)
    if (verification) params.set('verification', verification)
    if (escalated) params.set('escalated', escalated)
    params.set('sort_by', sortBy)
    fetch(`/api/assistant/executions?${params.toString()}`, { cache: 'no-store' })
      .then((res) => (res.ok ? res.json() : []))
      .then((data) => {
        if (active) setRows(data as ExecutionRow[])
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [search, category, verification, escalated, sortBy])

  const openDetail = async (id: string) => {
    const res = await fetch(`/api/assistant/executions/${id}`, { cache: 'no-store' })
    if (!res.ok) return
    const row = await res.json()
    setSelectedTrace({
      executionId: id,
      status: row.status,
      routing: row.routing,
      graph: row.graph,
      events: row.events ?? [],
      verification: row.verification,
      telemetry: row.telemetry,
      citations: row.citations ?? [],
      escalations: row.escalations ?? [],
      toolResults: row.tool_results ?? [],
    })
  }

  return (
    <div className="nr-app">
      <SubpageHeader />
      <main className="nr-subpage">
        <div className="row">
          <div>
            <div className="eyebrow">Owner-Scoped Observability</div>
            <h1 style={{ fontSize: '1.8rem', marginTop: '0.25rem' }}>Execution History</h1>
            <p style={{ color: 'var(--nr-muted)', fontSize: '0.9rem' }}>
              Search and inspect real executions isolated to your current session.
            </p>
          </div>
        </div>

        <section
          className="nr-kv"
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))',
            gap: '0.6rem',
            padding: '0.85rem',
          }}
        >
          <label style={{ fontSize: '0.78rem' }}>
            Search
            <input
              placeholder="Prompt or answer text…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          <label style={{ fontSize: '0.78rem' }}>
            Task Category
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">All categories</option>
              <option value="general_qa">general_qa</option>
              <option value="math_symbolic">math_symbolic</option>
              <option value="coding">coding</option>
              <option value="document_qa">document_qa</option>
              <option value="data_analysis">data_analysis</option>
              <option value="vision">vision</option>
              <option value="audio">audio</option>
            </select>
          </label>
          <label style={{ fontSize: '0.78rem' }}>
            Verification
            <select value={verification} onChange={(e) => setVerification(e.target.value)}>
              <option value="">All outcomes</option>
              <option value="exact_verified">exact_verified</option>
              <option value="evidence_supported">evidence_supported</option>
              <option value="not_independently_verified">not_independently_verified</option>
              <option value="verification_failed">verification_failed</option>
              <option value="insufficient_evidence">insufficient_evidence</option>
            </select>
          </label>
          <label style={{ fontSize: '0.78rem' }}>
            Escalation
            <select value={escalated} onChange={(e) => setEscalated(e.target.value)}>
              <option value="">All</option>
              <option value="true">Escalated only</option>
              <option value="false">No escalation</option>
            </select>
          </label>
          <label style={{ fontSize: '0.78rem' }}>
            Sort
            <select
              value={sortBy}
              onChange={(e) =>
                setSortBy(e.target.value as 'recent' | 'duration_desc' | 'duration_asc')
              }
            >
              <option value="recent">Newest first</option>
              <option value="duration_desc">Longest duration</option>
              <option value="duration_asc">Shortest duration</option>
            </select>
          </label>
          <div style={{ display: 'flex', alignItems: 'flex-end' }}>
            <button type="button" className="nr-icon-btn nr-send-btn" onClick={() => void fetchRows()}>
              <Search size={14} /> Apply
            </button>
          </div>
        </section>

        <section className="nr-kv" style={{ padding: '0.85rem', overflowX: 'auto' }}>
          {loading ? (
            <p style={{ color: 'var(--nr-muted)' }}>Loading execution history…</p>
          ) : rows.length === 0 ? (
            <p style={{ color: 'var(--nr-muted)' }}>
              No executions recorded in this session yet. Ask a question on the Assistant page.
            </p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Prompt</th>
                  <th>Category</th>
                  <th>Model</th>
                  <th>Verification</th>
                  <th>Esc.</th>
                  <th>Duration</th>
                  <th>Tokens</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td style={{ maxWidth: 260 }}>{row.prompt_preview}</td>
                    <td>{row.task_category}</td>
                    <td>{row.selected_model ?? 'None'}</td>
                    <td>{row.verification_status ?? 'N/A'}</td>
                    <td>{row.escalation_count ?? 0}</td>
                    <td>
                      {typeof row.total_wall_ms === 'number'
                        ? `${(row.total_wall_ms / 1000).toFixed(2)} s`
                        : 'Unavailable'}
                    </td>
                    <td>{row.output_tokens ?? 'Unavailable'}</td>
                    <td style={{ display: 'flex', gap: '0.35rem' }}>
                      <button
                        type="button"
                        className="nr-icon-btn"
                        onClick={() => void openDetail(row.id)}
                      >
                        Inspect
                      </button>
                      <a
                        className="nr-icon-btn"
                        href={`/api/assistant/executions/${row.id}/report?format=markdown`}
                        download={`neuroroute-${row.id.slice(0, 8)}.md`}
                      >
                        <Download size={13} /> MD
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        {selectedTrace && (
          <div
            style={{
              border: '1px solid var(--nr-border)',
              borderRadius: '0.75rem',
              overflow: 'hidden',
              maxHeight: '72vh',
              display: 'grid',
            }}
          >
            <ExecutionInspector
              trace={selectedTrace}
              onClose={() => setSelectedTrace(null)}
            />
          </div>
        )}
      </main>
    </div>
  )
}
