'use client'

import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import {
  Activity,
  Check,
  ChevronRight,
  Copy,
  Edit3,
  FileText,
  GitBranch,
  Image as ImageIcon,
  Menu,
  Mic,
  MicOff,
  Moon,
  Paperclip,
  Pencil,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  Square,
  Sun,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  X,
} from 'lucide-react'
import { Brand } from '@/components/brand'
import type {
  AgentExecutionGraph,
  AssistantStatus,
  BudgetAllocation,
  ChatMessage,
  ComplexityAssessment,
  ConversationItem,
  DocumentItem,
  EscalationRecord,
  ExecutionTelemetry,
  LiveExecutionTrace,
  OperatingMode,
  RetrievedCitation,
  RoutingPreference,
  RoutingSummary,
  VerificationSummary,
} from '@/lib/assistant-types'
import { ExecutionInspector } from './ExecutionInspector'
import { MarkdownRenderer } from './MarkdownRenderer'

const STARTERS = [
  {
    title: 'Exact symbolic math',
    desc: 'Routes to SymPy + verification',
    prompt: 'Solve x^2 - 7x + 12 = 0 and verify the roots.',
  },
  {
    title: 'Deterministic tools + units',
    desc: 'Parallel calculator & unit conversion',
    prompt: 'Convert 42 miles to km and calculate 18% of 2450.',
  },
  {
    title: 'CSV data analysis',
    desc: 'Structured statistics tool + summary',
    prompt:
      'Analyze these monthly metrics:\nmonth,revenue,users\nJan,12400,310\nFeb,15800,405\nMar,19200,490',
  },
  {
    title: 'Technical architecture',
    desc: 'Escalates to stronger reasoning tier',
    prompt:
      'Compare PostgreSQL row-level security vs application-layer tenant filtering for a multi-tenant AI API.',
  },
] as const

interface StagedImage {
  filename: string
  mime_type: 'image/png' | 'image/jpeg' | 'image/webp' | 'image/gif'
  data_base64: string
}

interface StagedAudio {
  filename: string
  mime_type: 'audio/webm' | 'audio/wav' | 'audio/mpeg' | 'audio/mp4' | 'audio/ogg'
  data_base64: string
}

function readFileBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const res = String(reader.result ?? '')
      const idx = res.indexOf(',')
      resolve(idx >= 0 ? res.slice(idx + 1) : res)
    }
    reader.onerror = () => reject(new Error('Failed to read file'))
    reader.readAsDataURL(file)
  })
}

export function AssistantWorkspace({
  belowFold,
}: {
  belowFold?: React.ReactNode
}) {
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [inspectorOpen, setInspectorOpen] = useState(false)
  const [theme, setTheme] = useState<'dark' | 'light'>('light')

  const [status, setStatus] = useState<AssistantStatus | null>(null)
  const [workspaceId, setWorkspaceId] = useState<string | null>(null)
  const [conversations, setConversations] = useState<ConversationItem[]>([])
  const [activeConvId, setActiveConvId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [documents, setDocuments] = useState<DocumentItem[]>([])
  const [selectedDocs, setSelectedDocs] = useState<string[]>([])

  const [prompt, setPrompt] = useState('')
  const [mode, setMode] = useState<OperatingMode>('adaptive')
  const [routingMode, setRoutingMode] = useState<RoutingPreference>('adaptive')
  const [previewOnly, setPreviewOnly] = useState(false)
  const [stagedImages, setStagedImages] = useState<StagedImage[]>([])
  const [stagedAudio, setStagedAudio] = useState<StagedAudio | null>(null)
  const [recording, setRecording] = useState(false)
  const mediaRecorderRef = useRef<MediaRecorder | null>(null)

  const [streaming, setStreaming] = useState(false)
  const [streamingText, setStreamingText] = useState('')
  const [activeExecId, setActiveExecId] = useState<string | null>(null)
  const [traces, setTraces] = useState<Record<string, LiveExecutionTrace>>({})
  const [inspectedExecId, setInspectedExecId] = useState<string | null>(null)
  const [errorBanner, setErrorBanner] = useState<string | null>(null)
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [feedbackMap, setFeedbackMap] = useState<Record<string, 'helpful' | 'unhelpful'>>({})
  const [editingConvId, setEditingConvId] = useState<string | null>(null)
  const [editingTitle, setEditingTitle] = useState('')
  const [uploadingDoc, setUploadingDoc] = useState(false)

  const abortRef = useRef<AbortController | null>(null)
  const threadRef = useRef<HTMLDivElement | null>(null)
  const nearBottomRef = useRef(true)
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  useEffect(() => {
    const saved = (localStorage.getItem('neuroroute-theme') as 'dark' | 'light' | null) ?? 'light'
    document.documentElement.dataset.theme = saved
    queueMicrotask(() => {
      if (saved !== 'light') setTheme(saved)
      if (window.innerWidth < 1024) setSidebarOpen(false)
    })
    const onResize = () => {
      if (window.innerWidth < 1024) setSidebarOpen(false)
    }
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  const toggleTheme = () => {
    const next = theme === 'light' ? 'dark' : 'light'
    setTheme(next)
    document.documentElement.dataset.theme = next
    localStorage.setItem('neuroroute-theme', next)
  }

  useEffect(() => {
    let active = true
    const retryDelaysMs = [4000, 8000, 12000, 15000]
    ;(async () => {
      for (let attempt = 0; attempt <= retryDelaysMs.length; attempt += 1) {
        if (!active) return
        try {
          const [stRes, sessRes] = await Promise.all([
            fetch('/api/assistant/status', { cache: 'no-store' }),
            fetch('/api/assistant/session', { cache: 'no-store' }),
          ])
          let nextStatus: AssistantStatus | null = null
          if (active && stRes.ok) {
            nextStatus = (await stRes.json()) as AssistantStatus
            setStatus(nextStatus)
          }
          if (active && sessRes.ok) {
            const sess = (await sessRes.json()) as {
              authenticated?: boolean
              workspace_id?: string | null
            }
            setWorkspaceId(sess.workspace_id ?? null)
            if (sess.authenticated) {
              const [cRes, dRes] = await Promise.all([
                fetch('/api/assistant/conversations', { cache: 'no-store' }),
                fetch('/api/assistant/documents', { cache: 'no-store' }),
              ])
              if (active && cRes.ok) setConversations((await cRes.json()) as ConversationItem[])
              if (active && dRes.ok) setDocuments((await dRes.json()) as DocumentItem[])
            }
          }
          if (nextStatus?.backend_available || !nextStatus?.backend_waking) {
            break
          }
        } catch {
          // Non-fatal; bounded retry below if attempts remain
        }
        if (attempt < retryDelaysMs.length) {
          await new Promise((resolve) => setTimeout(resolve, retryDelaysMs[attempt]))
        }
      }
    })()
    return () => {
      active = false
    }
  }, [])

  const loadConversation = async (id: string) => {
    setActiveConvId(id)
    setErrorBanner(null)
    if (window.innerWidth < 1024) setSidebarOpen(false)
    const res = await fetch(`/api/assistant/conversations/${id}/messages`, { cache: 'no-store' })
    if (res.ok) {
      setMessages((await res.json()) as ChatMessage[])
    }
  }

  const inspectExecution = async (execId: string) => {
    setInspectedExecId(execId)
    setInspectorOpen(true)
    if (traces[execId]) return
    const res = await fetch(`/api/assistant/executions/${execId}`, { cache: 'no-store' })
    if (res.ok) {
      const row = await res.json()
      setTraces((prev) => ({
        ...prev,
        [execId]: {
          executionId: execId,
          status: row.status,
          routing: row.routing,
          graph: row.graph,
          events: row.events ?? [],
          verification: row.verification,
          telemetry: row.telemetry,
          citations: row.citations ?? [],
          escalations: row.escalations ?? [],
          toolResults: row.tool_results ?? [],
        },
      }))
    }
  }

  const handleThreadScroll = () => {
    const el = threadRef.current
    if (!el) return
    nearBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120
  }

  useEffect(() => {
    if (nearBottomRef.current && threadRef.current) {
      threadRef.current.scrollTop = threadRef.current.scrollHeight
    }
  }, [messages, streamingText])

  const submitPrompt = async (
    overrideText?: string,
    truncateFromMessageId?: string,
  ) => {
    const text = (overrideText ?? prompt).trim()
    if (!text || streaming) return
    setErrorBanner(null)
    setStreaming(true)
    setStreamingText('')

    const optimisticUser: ChatMessage = {
      id: `temp-${crypto.randomUUID()}`,
      conversation_id: activeConvId ?? 'pending',
      role: 'user',
      content: text,
      attachments: [
        ...selectedDocs.map((id) => ({ type: 'document', id })),
        ...stagedImages.map((img) => ({ type: 'image', filename: img.filename })),
        ...(stagedAudio ? [{ type: 'audio', filename: stagedAudio.filename }] : []),
      ],
    }

    if (!previewOnly) {
      setMessages((prev) => {
        if (!truncateFromMessageId) return [...prev, optimisticUser]
        const idx = prev.findIndex((m) => m.id === truncateFromMessageId)
        return idx >= 0 ? [...prev.slice(0, idx), optimisticUser] : [...prev, optimisticUser]
      })
      if (!overrideText) setPrompt('')
    }

    const controller = new AbortController()
    abortRef.current = controller
    let currentExecId: string | null = null
    let returnedConvId: string | null = activeConvId

    try {
      const response = await fetch('/api/assistant/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: controller.signal,
        body: JSON.stringify({
          conversation_id: activeConvId,
          prompt: text,
          mode,
          routing_mode: routingMode,
          preview_only: previewOnly,
          document_ids: selectedDocs,
          images: stagedImages,
          audio: stagedAudio,
          truncate_from_message_id: truncateFromMessageId ?? null,
        }),
      })
      if (!response.ok || !response.body) {
        const errJson = await response.json().catch(() => null)
        throw new Error(
          response.status === 429
            ? 'Session rate limit reached. Please wait a moment and try again.'
            : String(errJson?.detail ?? 'NeuroRoute backend is unavailable right now.'),
        )
      }

      setStagedImages([])
      setStagedAudio(null)

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      const applyEvent = (rawEv: {
        execution_id: string
        conversation_id?: string
        sequence: number
        kind: string
        timestamp: string
        node_id?: string | null
        payload: Record<string, unknown>
      }) => {
        currentExecId = rawEv.execution_id
        setActiveExecId(rawEv.execution_id)
        setInspectedExecId(rawEv.execution_id)
        if (rawEv.conversation_id && !previewOnly) {
          returnedConvId = rawEv.conversation_id
          setActiveConvId(rawEv.conversation_id)
        }

        if (rawEv.kind === 'response.delta') {
          const piece = String(rawEv.payload.text ?? '')
          if (rawEv.payload.replace) setStreamingText(piece)
          else setStreamingText((prev) => prev + piece)
          return
        }

        setTraces((prev) => {
          const existing: LiveExecutionTrace = prev[rawEv.execution_id] ?? {
            executionId: rawEv.execution_id,
            status: 'running',
            events: [],
            citations: [],
            escalations: [],
            toolResults: [],
          }
          const next: LiveExecutionTrace = {
            ...existing,
            events: [
              ...existing.events,
              {
                sequence: rawEv.sequence,
                kind: rawEv.kind,
                timestamp: rawEv.timestamp,
                node_id: rawEv.node_id,
                payload: rawEv.payload,
              },
            ],
          }
          if (rawEv.kind === 'input.analyzed') {
            next.assessment = rawEv.payload as unknown as ComplexityAssessment
          } else if (rawEv.kind === 'budget.allocated') {
            next.budget = rawEv.payload as unknown as BudgetAllocation
          } else if (rawEv.kind === 'routing.evaluated') {
            next.routing = rawEv.payload as unknown as RoutingSummary
          } else if (rawEv.kind === 'graph.compiled' || rawEv.kind === 'graph.revised') {
            next.graph = rawEv.payload as unknown as AgentExecutionGraph
          } else if (rawEv.kind === 'node.started' && next.graph && rawEv.node_id) {
            next.graph = {
              ...next.graph,
              nodes: next.graph.nodes.map((n) =>
                n.id === rawEv.node_id ? { ...n, status: 'running' } : n,
              ),
            }
          } else if (rawEv.kind === 'node.completed' && next.graph && rawEv.node_id) {
            next.graph = {
              ...next.graph,
              nodes: next.graph.nodes.map((n) =>
                n.id === rawEv.node_id
                  ? {
                      ...n,
                      status: 'completed',
                      wall_ms:
                        typeof rawEv.payload.wall_ms === 'number'
                          ? rawEv.payload.wall_ms
                          : n.wall_ms,
                    }
                  : n,
              ),
            }
          } else if (rawEv.kind === 'node.failed' && next.graph && rawEv.node_id) {
            next.graph = {
              ...next.graph,
              nodes: next.graph.nodes.map((n) =>
                n.id === rawEv.node_id ? { ...n, status: 'failed' } : n,
              ),
            }
          } else if (rawEv.kind === 'retrieval.completed') {
            next.citations = (rawEv.payload.citations as RetrievedCitation[]) ?? []
          } else if (rawEv.kind === 'tool.completed') {
            next.toolResults = [
              ...next.toolResults,
              rawEv.payload as unknown as LiveExecutionTrace['toolResults'][number],
            ]
          } else if (rawEv.kind === 'verification.completed') {
            next.verification = rawEv.payload as unknown as VerificationSummary
          } else if (rawEv.kind === 'escalation.triggered') {
            next.escalations = [
              ...next.escalations,
              rawEv.payload as unknown as EscalationRecord,
            ]
          } else if (
            rawEv.kind === 'execution.completed' ||
            rawEv.kind === 'execution.abstained' ||
            rawEv.kind === 'execution.failed' ||
            rawEv.kind === 'execution.cancelled'
          ) {
            next.status = rawEv.kind.replace('execution.', '')
            if (rawEv.payload.verification) {
              next.verification = rawEv.payload.verification as VerificationSummary
            }
            if (rawEv.payload.telemetry) {
              next.telemetry = rawEv.payload.telemetry as ExecutionTelemetry
            }
            if (rawEv.payload.graph) {
              next.graph = rawEv.payload.graph as AgentExecutionGraph
            }
            if (Array.isArray(rawEv.payload.citations)) {
              next.citations = rawEv.payload.citations as RetrievedCitation[]
            }
            if (Array.isArray(rawEv.payload.tool_results)) {
              next.toolResults = rawEv.payload.tool_results as LiveExecutionTrace['toolResults']
            }
            if (Array.isArray(rawEv.payload.escalations)) {
              next.escalations = rawEv.payload.escalations as EscalationRecord[]
            }
            if (typeof rawEv.payload.answer === 'string' && rawEv.payload.answer) {
              setStreamingText(rawEv.payload.answer)
            }
          }
          return { ...prev, [rawEv.execution_id]: next }
        })
      }

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const blocks = buffer.split('\n\n')
        buffer = blocks.pop() ?? ''
        for (const block of blocks) {
          const dataLine = block
            .split('\n')
            .find((line) => line.startsWith('data: '))
          if (!dataLine) continue
          try {
            applyEvent(JSON.parse(dataLine.slice(6)))
          } catch {
            // ignore malformed frame
          }
        }
      }

      if (previewOnly) {
        setInspectorOpen(true)
      } else if (returnedConvId) {
        await loadConversation(returnedConvId)
        const cRes = await fetch('/api/assistant/conversations', { cache: 'no-store' })
        if (cRes.ok) setConversations((await cRes.json()) as ConversationItem[])
      }
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        setErrorBanner((err as Error).message || 'Request failed.')
        if (!overrideText) setPrompt(text)
      }
    } finally {
      setStreaming(false)
      setStreamingText('')
      setActiveExecId(null)
      abortRef.current = null
      if (currentExecId) setInspectedExecId(currentExecId)
    }
  }

  const stopGeneration = async () => {
    abortRef.current?.abort()
    if (activeExecId) {
      await fetch(`/api/assistant/executions/${activeExecId}/cancel`, {
        method: 'POST',
      }).catch(() => null)
    }
  }

  const handleAttachmentPick = async (files: FileList | null) => {
    if (!files || !files.length) return
    setErrorBanner(null)
    for (const file of Array.from(files)) {
      if (file.type.startsWith('image/')) {
        if (status && !status.vision_available) {
          setErrorBanner('Image vision analysis is disabled on this deployment.')
          continue
        }
        if (file.size > 3 * 1024 * 1024) {
          setErrorBanner('Images must be under 3 MB.')
          continue
        }
        const b64 = await readFileBase64(file)
        const mime = (
          ['image/png', 'image/jpeg', 'image/webp', 'image/gif'].includes(file.type)
            ? file.type
            : 'image/png'
        ) as StagedImage['mime_type']
        setStagedImages((prev) => [
          ...prev.slice(0, 2),
          { filename: file.name, mime_type: mime, data_base64: b64 },
        ])
      } else if (file.type.startsWith('audio/')) {
        if (status && !status.audio_available) {
          setErrorBanner('Audio transcription is disabled on this deployment.')
          continue
        }
        if (file.size > 6 * 1024 * 1024) {
          setErrorBanner('Audio files must be under 6 MB.')
          continue
        }
        const b64 = await readFileBase64(file)
        setStagedAudio({
          filename: file.name,
          mime_type: 'audio/webm',
          data_base64: b64,
        })
      } else {
        setUploadingDoc(true)
        try {
          const fd = new FormData()
          fd.append('file', file)
          const res = await fetch('/api/assistant/documents', {
            method: 'POST',
            body: fd,
          })
          if (!res.ok) {
            const err = await res.json().catch(() => null)
            throw new Error(String(err?.detail ?? 'Document upload failed'))
          }
          const created = (await res.json()) as {
            document_id: string
            source: string
            chunks: number
          }
          setDocuments((prev) => [
            ...prev,
            { id: created.document_id, source: created.source, chunks: created.chunks },
          ])
          setSelectedDocs((prev) => [...new Set([...prev, created.document_id])])
        } catch (err) {
          setErrorBanner((err as Error).message)
        } finally {
          setUploadingDoc(false)
        }
      }
    }
  }

  const toggleMicRecording = async () => {
    if (status && !status.audio_available) {
      setErrorBanner('Audio transcription is disabled on this deployment.')
      return
    }
    if (recording) {
      mediaRecorderRef.current?.stop()
      setRecording(false)
      return
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      setErrorBanner('Microphone recording is not supported in this browser.')
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const recorder = new MediaRecorder(stream)
      const chunks: Blob[] = []
      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunks.push(ev.data)
      }
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop())
        const blob = new Blob(chunks, { type: 'audio/webm' })
        const file = new File([blob], 'voice-note.webm', { type: 'audio/webm' })
        const b64 = await readFileBase64(file)
        setStagedAudio({
          filename: 'voice-note.webm',
          mime_type: 'audio/webm',
          data_base64: b64,
        })
      }
      mediaRecorderRef.current = recorder
      recorder.start()
      setRecording(true)
    } catch {
      setErrorBanner('Microphone permission was denied or unavailable.')
    }
  }

  const deleteDocument = async (id: string) => {
    const res = await fetch(`/api/assistant/documents/${id}`, { method: 'DELETE' })
    if (res.ok) {
      setDocuments((prev) => prev.filter((d) => d.id !== id))
      setSelectedDocs((prev) => prev.filter((d) => d !== id))
    }
  }

  const renameConv = async (id: string) => {
    const title = editingTitle.trim()
    setEditingConvId(null)
    if (!title) return
    const res = await fetch(`/api/assistant/conversations/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title }),
    })
    if (res.ok) {
      const updated = (await res.json()) as ConversationItem
      setConversations((prev) => prev.map((c) => (c.id === id ? updated : c)))
    }
  }

  const deleteConv = async (id: string) => {
    const res = await fetch(`/api/assistant/conversations/${id}`, { method: 'DELETE' })
    if (res.ok) {
      setConversations((prev) => prev.filter((c) => c.id !== id))
      if (activeConvId === id) {
        setActiveConvId(null)
        setMessages([])
      }
    }
  }

  const sendFeedback = async (execId: string, rating: 'helpful' | 'unhelpful') => {
    setFeedbackMap((prev) => ({ ...prev, [execId]: rating }))
    await fetch('/api/assistant/feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ execution_id: execId, rating }),
    }).catch(() => null)
  }

  const activeTrace = inspectedExecId ? traces[inspectedExecId] ?? null : null
  const online = Boolean(status?.backend_available && status?.live_inference_available)

  return (
    <div className="nr-app">
      <header className="nr-topbar">
        <div className="nr-topbar-left">
          <button
            type="button"
            className="nr-icon-btn"
            aria-label="Toggle conversation sidebar"
            onClick={() => setSidebarOpen((v) => !v)}
          >
            <Menu size={17} />
          </button>
          <Brand />
          <nav className="nr-nav-links" aria-label="Primary navigation">
            <Link href="/" className="nr-nav-link" data-active="true">
              Assistant
            </Link>
            <Link href="/history" className="nr-nav-link">
              History
            </Link>
            <Link href="/analytics" className="nr-nav-link">
              Analytics
            </Link>
            <Link href="/evaluation" className="nr-nav-link">
              Evaluation
            </Link>
            <Link href="/archive" className="nr-nav-link">
              Archive
            </Link>
          </nav>
        </div>

        <div className="nr-topbar-right">
          <span
            className="nr-status-pill"
            role="status"
            title={
              status
                ? `Vision: ${status.vision_available ? 'on' : 'off'} · Audio: ${status.audio_available ? 'on' : 'off'} · Embeddings: ${status.embedding_available ? 'on' : 'off'} · NLI: ${status.nli_available ? 'on' : 'off'}`
                : 'Live inference service status'
            }
          >
            <span className="nr-status-dot" data-online={online} />
            <span>
              {!status
                ? 'Checking…'
                : online
                  ? `${status.models.filter((m) => m.available).length} models ready`
                  : status.backend_available
                    ? 'Tools ready · LLM unconfigured'
                    : status.backend_waking
                      ? 'Waking backend (cold start)…'
                      : 'Backend offline'}
            </span>
          </span>
          <button
            type="button"
            className="nr-icon-btn"
            data-active={inspectorOpen}
            onClick={() => setInspectorOpen((v) => !v)}
          >
            <GitBranch size={15} />
            <span>Inspector</span>
          </button>
          <button
            type="button"
            className="nr-icon-btn"
            aria-label="Toggle light and dark theme"
            onClick={toggleTheme}
          >
            {theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}
          </button>
        </div>
      </header>

      <div
        className="nr-workspace"
        data-sidebar={sidebarOpen ? 'open' : 'closed'}
        data-inspector={inspectorOpen ? 'open' : 'closed'}
      >
        <aside className="nr-sidebar" aria-label="Conversations and documents">
          <div className="nr-sidebar-head">
            <button
              type="button"
              className="nr-icon-btn nr-new-chat"
              onClick={() => {
                setActiveConvId(null)
                setMessages([])
                setErrorBanner(null)
                if (window.innerWidth < 1024) setSidebarOpen(false)
              }}
            >
              <Plus size={16} /> New conversation
            </button>
          </div>

          <div className="nr-sidebar-scroll">
            <div>
              <div className="nr-section-label">Conversations</div>
              {conversations.length === 0 ? (
                <div style={{ fontSize: '0.78rem', color: 'var(--nr-muted)', padding: '0.25rem 0.35rem' }}>
                  No saved threads yet.
                </div>
              ) : (
                conversations.map((conv) => (
                  <div
                    key={conv.id}
                    className="nr-conv-item"
                    data-selected={conv.id === activeConvId}
                  >
                    {editingConvId === conv.id ? (
                      <input
                        value={editingTitle}
                        autoFocus
                        onChange={(e) => setEditingTitle(e.target.value)}
                        onBlur={() => void renameConv(conv.id)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') void renameConv(conv.id)
                          if (e.key === 'Escape') setEditingConvId(null)
                        }}
                        style={{ padding: '0.2rem 0.4rem', fontSize: '0.8rem', margin: 0 }}
                      />
                    ) : (
                      <>
                        <button
                          type="button"
                          className="nr-conv-title"
                          onClick={() => void loadConversation(conv.id)}
                        >
                          {conv.title}
                        </button>
                        <div className="nr-conv-actions">
                          <button
                            type="button"
                            aria-label="Rename conversation"
                            onClick={() => {
                              setEditingConvId(conv.id)
                              setEditingTitle(conv.title)
                            }}
                          >
                            <Pencil size={12} />
                          </button>
                          <button
                            type="button"
                            aria-label="Delete conversation"
                            onClick={() => void deleteConv(conv.id)}
                          >
                            <Trash2 size={12} />
                          </button>
                        </div>
                      </>
                    )}
                  </div>
                ))
              )}
            </div>

            <div>
              <div className="nr-section-label">Knowledge Documents ({documents.length})</div>
              {documents.length === 0 ? (
                <div style={{ fontSize: '0.77rem', color: 'var(--nr-muted)', padding: '0.25rem 0.35rem' }}>
                  Attach PDF, TXT, MD, CSV, or DOCX files in the composer for scoped RAG.
                </div>
              ) : (
                documents.map((doc) => {
                  const active = selectedDocs.includes(doc.id)
                  return (
                    <div key={doc.id} className="nr-conv-item" data-selected={active}>
                      <button
                        type="button"
                        className="nr-conv-title"
                        onClick={() =>
                          setSelectedDocs((prev) =>
                            active ? prev.filter((d) => d !== doc.id) : [...prev, doc.id],
                          )
                        }
                      >
                        {active ? '☑ ' : '☐ '}
                        {doc.source} ({doc.chunks})
                      </button>
                      <div className="nr-conv-actions">
                        <button
                          type="button"
                          aria-label={`Delete ${doc.source}`}
                          onClick={() => void deleteDocument(doc.id)}
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    </div>
                  )
                })
              )}
            </div>
          </div>

          <div
            style={{
              padding: '0.65rem 0.75rem',
              borderTop: '1px solid var(--nr-border)',
              fontSize: '0.74rem',
              color: 'var(--nr-muted)',
              display: 'grid',
              gap: '0.35rem',
            }}
          >
            <div>
              Session:{' '}
              <strong>{workspaceId ? `Isolated (${workspaceId.slice(0, 8)})` : 'Guest pending'}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: '0.5rem' }}>
              <Link href="/login">Operator sign-in</Link>
              <Link href="/requirements">Requirements</Link>
            </div>
          </div>
        </aside>

        <main className="nr-main">
          <div className="nr-thread" ref={threadRef} onScroll={handleThreadScroll}>
            <div className="nr-thread-inner">
              {messages.length === 0 && !streaming ? (
                <section className="nr-welcome">
                  <div>
                    <div className="eyebrow" style={{ marginBottom: '0.5rem' }}>
                      Adaptive Computational Intelligence · SNH-AI-02
                    </div>
                    <h1>Ask anything. Inspect every model, tool, and decision.</h1>
                    <p style={{ marginTop: '0.6rem' }}>
                      NeuroRoute analyzes complexity, consults trained routing estimators, executes
                      deterministic SymPy &amp; data tools, retrieves evidence, verifies outputs,
                      and escalates automatically within your budget.
                    </p>
                  </div>

                  <div className="nr-starters">
                    {STARTERS.map((s) => (
                      <button
                        key={s.title}
                        type="button"
                        className="nr-starter"
                        onClick={() => void submitPrompt(s.prompt)}
                      >
                        <strong>{s.title}</strong>
                        <small>{s.desc}</small>
                      </button>
                    ))}
                  </div>
                </section>
              ) : (
                <>
                  {messages.map((msg, idx) => {
                    const trace = msg.execution_id ? traces[msg.execution_id] : undefined
                    const tel = msg.metadata?.telemetry ?? trace?.telemetry
                    const ver = msg.metadata?.verification ?? trace?.verification
                    const cites = msg.metadata?.citations ?? trace?.citations ?? []
                    return (
                      <div key={msg.id} className="nr-msg" data-role={msg.role}>
                        {msg.role === 'user' ? (
                          <div className="nr-user-bubble">
                            <div>{msg.content}</div>
                            {msg.attachments && msg.attachments.length > 0 && (
                              <div className="nr-citations" style={{ marginTop: '0.45rem' }}>
                                {msg.attachments.map((att, i) => (
                                  <span key={i} className="nr-citation-chip">
                                    {att.type}: {att.filename ?? att.id?.slice(0, 8)}
                                  </span>
                                ))}
                              </div>
                            )}
                            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '0.3rem' }}>
                              <button
                                type="button"
                                className="nr-icon-btn"
                                style={{ minHeight: '1.5rem', padding: '0.1rem 0.45rem', fontSize: '0.72rem' }}
                                onClick={() => setPrompt(msg.content)}
                                title="Edit & resubmit"
                              >
                                <Edit3 size={11} /> Edit
                              </button>
                            </div>
                          </div>
                        ) : (
                          <div className="nr-assistant-card">
                            {msg.execution_id && (
                              <button
                                type="button"
                                className="nr-exec-pill"
                                onClick={() => void inspectExecution(msg.execution_id!)}
                              >
                                <Activity size={13} />
                                <span>
                                  {tel?.models_used?.join(', ') || tel?.tools_used?.join(', ') || 'Execution'}
                                </span>
                                <span>·</span>
                                <span>{ver?.status?.replaceAll('_', ' ') ?? 'unverified'}</span>
                                {typeof tel?.total_wall_ms === 'number' && (
                                  <>
                                    <span>·</span>
                                    <span>{(tel.total_wall_ms / 1000).toFixed(2)}s</span>
                                  </>
                                )}
                                {typeof tel?.output_tokens === 'number' && (
                                  <>
                                    <span>·</span>
                                    <span>{tel.output_tokens} tok</span>
                                  </>
                                )}
                                <ChevronRight size={13} />
                              </button>
                            )}

                            <MarkdownRenderer content={msg.content} />

                            {cites.length > 0 && (
                              <div className="nr-citations">
                                {cites.map((c) => (
                                  <button
                                    key={c.chunk_id}
                                    type="button"
                                    className="nr-citation-chip"
                                    onClick={() =>
                                      msg.execution_id && void inspectExecution(msg.execution_id)
                                    }
                                  >
                                    <FileText size={11} style={{ display: 'inline', marginRight: 4 }} />
                                    {c.source}
                                    {c.similarity != null ? ` (${c.similarity.toFixed(2)})` : ''}
                                  </button>
                                ))}
                              </div>
                            )}

                            <div className="nr-msg-actions">
                              <button
                                type="button"
                                onClick={() => {
                                  void navigator.clipboard?.writeText(msg.content)
                                  setCopiedId(msg.id)
                                  setTimeout(() => setCopiedId(null), 1500)
                                }}
                              >
                                {copiedId === msg.id ? <Check size={12} /> : <Copy size={12} />}
                                {copiedId === msg.id ? 'Copied' : 'Copy'}
                              </button>
                              {idx > 0 && messages[idx - 1]?.role === 'user' && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    void submitPrompt(messages[idx - 1].content, messages[idx - 1].id)
                                  }
                                >
                                  <RefreshCw size={12} /> Regenerate
                                </button>
                              )}
                              {msg.execution_id && (
                                <>
                                  <button
                                    type="button"
                                    data-active={feedbackMap[msg.execution_id] === 'helpful'}
                                    onClick={() => void sendFeedback(msg.execution_id!, 'helpful')}
                                    aria-label="Mark helpful"
                                  >
                                    <ThumbsUp size={12} />
                                  </button>
                                  <button
                                    type="button"
                                    data-active={feedbackMap[msg.execution_id] === 'unhelpful'}
                                    onClick={() => void sendFeedback(msg.execution_id!, 'unhelpful')}
                                    aria-label="Mark unhelpful"
                                  >
                                    <ThumbsDown size={12} />
                                  </button>
                                </>
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    )
                  })}

                  {streaming && (
                    <div className="nr-msg" data-role="assistant">
                      <div className="nr-assistant-card">
                        {activeExecId && (
                          <button
                            type="button"
                            className="nr-exec-pill"
                            onClick={() => {
                              setInspectedExecId(activeExecId)
                              setInspectorOpen(true)
                            }}
                          >
                            <Activity size={13} />
                            <span>
                              {traces[activeExecId]?.events.at(-1)?.kind ?? 'Executing'} ·{' '}
                              {traces[activeExecId]?.routing?.selected_model ?? 'Routing…'}
                            </span>
                            <ChevronRight size={13} />
                          </button>
                        )}
                        {streamingText ? (
                          <MarkdownRenderer content={streamingText} />
                        ) : (
                          <div style={{ color: 'var(--nr-muted)', fontSize: '0.88rem' }}>
                            Analyzing task and compiling computational graph…
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>

          <div className="nr-composer-wrap">
            {errorBanner && (
              <div
                role="alert"
                style={{
                  width: 'min(780px, 100%)',
                  margin: '0 auto 0.5rem',
                  padding: '0.5rem 0.75rem',
                  borderRadius: '0.55rem',
                  border: '1px solid var(--nr-danger)',
                  color: 'var(--nr-danger)',
                  fontSize: '0.82rem',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                }}
              >
                <span>{errorBanner}</span>
                <button
                  type="button"
                  onClick={() => setErrorBanner(null)}
                  style={{ minHeight: 'auto', padding: '0.15rem', border: 0 }}
                >
                  <X size={14} />
                </button>
              </div>
            )}

            <div className="nr-composer">
              {(selectedDocs.length > 0 || stagedImages.length > 0 || stagedAudio) && (
                <div className="nr-citations">
                  {selectedDocs.map((id) => {
                    const doc = documents.find((d) => d.id === id)
                    return (
                      <span key={id} className="nr-citation-chip">
                        <FileText size={11} style={{ display: 'inline', marginRight: 4 }} />
                        {doc?.source ?? id.slice(0, 8)}
                        <button
                          type="button"
                          onClick={() => setSelectedDocs((p) => p.filter((x) => x !== id))}
                          style={{ marginLeft: 4, border: 0, padding: 0, minHeight: 'auto' }}
                        >
                          ×
                        </button>
                      </span>
                    )
                  })}
                  {stagedImages.map((img, i) => (
                    <span key={i} className="nr-citation-chip">
                      <ImageIcon size={11} style={{ display: 'inline', marginRight: 4 }} />
                      {img.filename}
                      <button
                        type="button"
                        onClick={() => setStagedImages((p) => p.filter((_, idx) => idx !== i))}
                        style={{ marginLeft: 4, border: 0, padding: 0, minHeight: 'auto' }}
                      >
                        ×
                      </button>
                    </span>
                  ))}
                  {stagedAudio && (
                    <span className="nr-citation-chip">
                      <Mic size={11} style={{ display: 'inline', marginRight: 4 }} />
                      {stagedAudio.filename}
                      <button
                        type="button"
                        onClick={() => setStagedAudio(null)}
                        style={{ marginLeft: 4, border: 0, padding: 0, minHeight: 'auto' }}
                      >
                        ×
                      </button>
                    </span>
                  )}
                </div>
              )}

              <textarea
                aria-label="Ask NeuroRoute"
                placeholder={
                  uploadingDoc
                    ? 'Extracting and indexing document…'
                    : 'Ask a question, paste math/code/CSV, or attach documents & images…'
                }
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    void submitPrompt()
                  }
                }}
                rows={2}
              />

              <div className="nr-composer-bar">
                <div className="nr-composer-tools">
                  <input
                    ref={fileInputRef}
                    type="file"
                    hidden
                    multiple
                    accept={[
                      '.txt,.md,.csv,.pdf,.docx',
                      !status || status.vision_available ? 'image/png,image/jpeg,image/webp' : '',
                      !status || status.audio_available ? 'audio/*' : '',
                    ]
                      .filter(Boolean)
                      .join(',')}
                    onChange={(e) => void handleAttachmentPick(e.target.files)}
                  />
                  <button
                    type="button"
                    className="nr-icon-btn"
                    title={
                      status && !status.vision_available && !status.audio_available
                        ? 'Attach document (vision and audio disabled on this deployment)'
                        : 'Attach document, image, or audio'
                    }
                    onClick={() => fileInputRef.current?.click()}
                  >
                    <Paperclip size={15} />
                  </button>
                  <button
                    type="button"
                    className="nr-icon-btn"
                    data-active={recording}
                    disabled={status !== null && !status.audio_available}
                    title={
                      status && !status.audio_available
                        ? 'Audio transcription disabled on this deployment'
                        : recording
                          ? 'Stop recording'
                          : 'Record voice question'
                    }
                    onClick={() => void toggleMicRecording()}
                  >
                    {recording ? <MicOff size={15} /> : <Mic size={15} />}
                  </button>

                  <div className="nr-mode-group" role="group" aria-label="Operating mode">
                    {(['fast', 'adaptive', 'thorough'] as const).map((m) => (
                      <button
                        key={m}
                        type="button"
                        data-active={mode === m}
                        onClick={() => setMode(m)}
                      >
                        {m[0].toUpperCase() + m.slice(1)}
                      </button>
                    ))}
                  </div>

                  <select
                    aria-label="Routing policy"
                    value={routingMode}
                    onChange={(e) => setRoutingMode(e.target.value as RoutingPreference)}
                    style={{
                      width: 'auto',
                      margin: 0,
                      padding: '0.25rem 0.45rem',
                      fontSize: '0.75rem',
                      minHeight: '1.9rem',
                    }}
                  >
                    <option value="adaptive">Auto Router</option>
                    <option value="capability">Capability Policy</option>
                    <option value="learned">Learned Estimator</option>
                    <option value="fixed_fast">Fixed Fast Tier</option>
                    <option value="fixed_strong">Fixed Strong Tier</option>
                  </select>

                  <button
                    type="button"
                    className="nr-icon-btn"
                    data-active={previewOnly}
                    title="Compile routing graph without spending inference tokens"
                    onClick={() => setPreviewOnly((v) => !v)}
                  >
                    <ShieldCheck size={14} />
                    <span>Preview Route</span>
                  </button>
                </div>

                {streaming ? (
                  <button
                    type="button"
                    className="nr-icon-btn"
                    style={{ borderColor: 'var(--nr-danger)', color: 'var(--nr-danger)' }}
                    onClick={() => void stopGeneration()}
                  >
                    <Square size={14} /> Stop
                  </button>
                ) : (
                  <button
                    type="button"
                    className="nr-icon-btn nr-send-btn"
                    disabled={!prompt.trim()}
                    onClick={() => void submitPrompt()}
                  >
                    <Send size={14} /> {previewOnly ? 'Preview' : 'Send'}
                  </button>
                )}
              </div>
            </div>
          </div>
        </main>

        <ExecutionInspector
          trace={activeTrace}
          onClose={() => setInspectorOpen(false)}
        />
      </div>

      {messages.length === 0 && belowFold}
    </div>
  )
}
