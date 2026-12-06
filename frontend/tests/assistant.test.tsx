// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { AssistantWorkspace } from '@/components/assistant/AssistantWorkspace'
import { ExecutionInspector } from '@/components/assistant/ExecutionInspector'
import type { LiveExecutionTrace } from '@/lib/assistant-types'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

it('renders the live assistant workspace as the primary experience without login redirect', () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(
      Response.json({
        backend_available: true,
        live_inference_available: true,
        models: [{ id: 'cloud-fast-gemini', available: true }],
      }),
    ),
  )
  render(<AssistantWorkspace />)
  expect(
    screen.getByRole('heading', { name: /Ask anything\. Inspect every model/i }),
  ).toBeTruthy()
  expect(screen.getByLabelText('Ask NeuroRoute')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Adaptive' })).toBeTruthy()
  expect(screen.getByRole('button', { name: /Preview Route/i })).toBeTruthy()
})

it('renders ExecutionInspector tabs with honest unavailable calibration disclosure', () => {
  const trace: LiveExecutionTrace = {
    executionId: '11111111-1111-1111-1111-111111111111',
    status: 'completed',
    assessment: {
      assessment_method: 'heuristic_plus_structural',
      task_category: 'math_symbolic',
      complexity_level: 'medium',
      modalities: ['text'],
      required_capabilities: ['text_generation', 'tool:sympy'],
      estimated_input_tokens: 12,
      estimated_subtasks: 1,
      requires_retrieval: false,
      requires_verification: true,
      recommended_tier: 'tier1_fast',
      recommended_strategy: 'Use SymPy verification.',
    },
    routing: {
      policy_used: 'capability-adaptive',
      trained_estimator_participated: true,
      trained_estimator_version: 'phase2b-models-v1',
      feature_schema: 'phase2b-features-v1',
      selected_component: 'cloud-fast-gemini',
      selected_model: 'gemini-2.5-flash-lite',
      selected_provider: 'gemini',
      selected_tier: 'tier1_fast',
      fallback_chain: [],
      explanation: 'Selected tier1_fast.',
      reason_codes: ['TRAINED_ESTIMATOR_SCORED'],
      candidates: [],
    },
    events: [
      {
        sequence: 1,
        kind: 'execution.accepted',
        timestamp: '2026-12-06T10:00:00Z',
        payload: {},
      },
    ],
    verification: {
      status: 'exact_verified',
      route_success_estimate: null,
      route_estimate_scope: 'original_qwen_reference_only',
      evidence_sufficiency: 'not_applicable',
      calibrated_answer_confidence: null,
      explanation: 'Matched exact SymPy result.',
      findings: [],
      wall_ms: 4.2,
    },
    citations: [],
    escalations: [],
    toolResults: [],
  }

  render(<ExecutionInspector trace={trace} onClose={() => {}} />)
  expect(screen.getByText('math_symbolic')).toBeTruthy()
  fireEvent.click(screen.getByRole('tab', { name: 'Verification' }))
  expect(screen.getByText('exact_verified')).toBeTruthy()
  expect(screen.getByText('Unavailable')).toBeTruthy()
})
