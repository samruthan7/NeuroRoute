'use client'

import { useMemo, useState } from 'react'
import {
  Background,
  Controls,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import type { AgentExecutionGraph, AgentNodeSpec } from '@/lib/assistant-types'
import { formatModelLabel } from '@/lib/model-labels'

function computeDepths(nodes: AgentNodeSpec[]): Map<string, number> {
  const byId = new Map(nodes.map((n) => [n.id, n]))
  const memo = new Map<string, number>()
  const depth = (id: string, seen = new Set<string>()): number => {
    if (memo.has(id)) return memo.get(id)!
    if (seen.has(id)) return 0
    seen.add(id)
    const node = byId.get(id)
    if (!node || !node.dependencies.length) {
      memo.set(id, 0)
      return 0
    }
    const d = 1 + Math.max(...node.dependencies.map((p) => depth(p, seen)))
    memo.set(id, d)
    return d
  }
  nodes.forEach((n) => depth(n.id))
  return memo
}

export function ExecutionGraphView({ graph }: { graph: AgentExecutionGraph }) {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const selectedNode = graph.nodes.find((n) => n.id === selectedId) ?? null

  const { nodes, edges } = useMemo(() => {
    const depths = computeDepths(graph.nodes)
    const rows = new Map<number, AgentNodeSpec[]>()
    graph.nodes.forEach((n) => {
      const d = depths.get(n.id) ?? 0
      rows.set(d, [...(rows.get(d) ?? []), n])
    })

    const rfNodes: Node[] = []
    rows.forEach((group, d) => {
      const totalWidth = group.length * 185
      group.forEach((n, idx) => {
        const x = idx * 185 - totalWidth / 2 + 95
        const y = d * 95
        const statusColor =
          n.status === 'completed'
            ? 'var(--nr-success)'
            : n.status === 'failed'
              ? 'var(--nr-danger)'
              : n.status === 'running'
                ? 'var(--nr-accent)'
                : 'var(--nr-muted)'
        rfNodes.push({
          id: n.id,
          position: { x, y },
          sourcePosition: Position.Bottom,
          targetPosition: Position.Top,
          data: {
            label: (
              <div style={{ textAlign: 'left', fontSize: '0.75rem', lineHeight: 1.3 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: '0.35rem' }}>
                  <strong style={{ color: 'var(--nr-text)' }}>{n.label}</strong>
                  <span style={{ color: statusColor, fontWeight: 650 }}>{n.status}</span>
                </div>
                <div style={{ color: 'var(--nr-muted)', fontSize: '0.68rem', marginTop: '0.15rem' }}>
                  {formatModelLabel(n.component)}
                  {typeof n.wall_ms === 'number' ? ` · ${n.wall_ms.toFixed(0)}ms` : ''}
                </div>
              </div>
            ),
          },
          style: {
            background: 'var(--nr-surface)',
            border: `1.5px ${n.status === 'skipped' ? 'dashed' : 'solid'} ${n.id === selectedId ? 'var(--nr-accent)' : statusColor}`,
            borderRadius: '0.5rem',
            padding: '0.45rem 0.6rem',
            width: 170,
            opacity: n.status === 'skipped' ? 0.68 : 1,
          },
        })
      })
    })

    const rfEdges: Edge[] = graph.edges.map((e, i) => ({
      id: `${e.source}-${e.target}-${i}`,
      source: e.source,
      target: e.target,
      animated: Boolean(e.conditional),
      style: {
        stroke: e.conditional ? 'var(--nr-warn)' : 'var(--nr-muted)',
        strokeDasharray: e.conditional ? '5 4' : undefined,
      },
      markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14 },
      label: e.label ?? undefined,
    }))

    return { nodes: rfNodes, edges: rfEdges }
  }, [graph, selectedId])

  return (
    <div style={{ display: 'grid', gap: '0.6rem' }}>
      <div
        style={{
          height: 310,
          border: '1px solid var(--nr-border)',
          borderRadius: '0.55rem',
          background: 'var(--nr-bg)',
          overflow: 'hidden',
        }}
      >
        <ReactFlow
          nodes={nodes}
          edges={edges}
          fitView
          nodesDraggable={false}
          onNodeClick={(_, node) => setSelectedId(node.id)}
        >
          <Background gap={16} size={1} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      {selectedNode && (
        <div className="nr-kv" style={{ display: 'grid', gap: '0.3rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <strong>{selectedNode.label}</strong>
            <span style={{ fontSize: '0.72rem', color: 'var(--nr-muted)' }}>
              {selectedNode.node_type} · rev {selectedNode.revision}
            </span>
          </div>
          <span style={{ fontSize: '0.78rem' }}>Component: {selectedNode.component}</span>
          <span style={{ fontSize: '0.78rem' }}>Status: {selectedNode.status}</span>
          {typeof selectedNode.wall_ms === 'number' && (
            <span style={{ fontSize: '0.78rem' }}>
              Duration: {selectedNode.wall_ms.toFixed(1)} ms
            </span>
          )}
          {(selectedNode.input_tokens != null || selectedNode.output_tokens != null) && (
            <span style={{ fontSize: '0.78rem' }}>
              Tokens: {selectedNode.input_tokens ?? 'Unavailable'} in /{' '}
              {selectedNode.output_tokens ?? 'Unavailable'} out
            </span>
          )}
          {selectedNode.output_summary && (
            <span style={{ fontSize: '0.78rem' }}>Output: {selectedNode.output_summary}</span>
          )}
          {selectedNode.error_detail && (
            <span style={{ fontSize: '0.78rem', color: 'var(--nr-danger)' }}>
              Error: {selectedNode.error_detail}
            </span>
          )}
        </div>
      )}
    </div>
  )
}
