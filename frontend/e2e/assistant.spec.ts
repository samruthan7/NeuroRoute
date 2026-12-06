import { expect, test } from '@playwright/test'

const sseBody = (prompt: string) =>
  [
    'id: 1\nevent: execution.accepted\ndata: {"execution_id":"22222222-2222-2222-2222-222222222222","conversation_id":"33333333-3333-3333-3333-333333333333","sequence":1,"kind":"execution.accepted","timestamp":"2026-12-06T10:00:00Z","payload":{}}\n\n',
    'id: 2\nevent: input.analyzed\ndata: {"execution_id":"22222222-2222-2222-2222-222222222222","conversation_id":"33333333-3333-3333-3333-333333333333","sequence":2,"kind":"input.analyzed","timestamp":"2026-12-06T10:00:00Z","node_id":"analyze","payload":{"assessment_method":"heuristic_plus_structural","task_category":"math_symbolic","complexity_level":"medium","modalities":["text"],"required_capabilities":["text_generation","tool:sympy"],"estimated_input_tokens":9,"estimated_subtasks":1,"requires_retrieval":false,"requires_verification":true,"recommended_tier":"tier1_fast","recommended_strategy":"Use SymPy + verification."}}\n\n',
    'id: 3\nevent: routing.evaluated\ndata: {"execution_id":"22222222-2222-2222-2222-222222222222","conversation_id":"33333333-3333-3333-3333-333333333333","sequence":3,"kind":"routing.evaluated","timestamp":"2026-12-06T10:00:00Z","node_id":"route","payload":{"policy_used":"capability-adaptive","trained_estimator_participated":true,"trained_estimator_version":"phase2b-models-v1","feature_schema":"phase2b-features-v1","selected_component":"cloud-fast-gemini","selected_model":"gemini-2.5-flash-lite","selected_provider":"gemini","selected_tier":"tier1_fast","fallback_chain":[],"explanation":"Selected tier1_fast for math_symbolic.","reason_codes":["TRAINED_ESTIMATOR_SCORED"],"candidates":[{"component_id":"cloud-fast-gemini","model_name":"gemini-2.5-flash-lite","provider":"gemini","tier":"tier1_fast","compatible":true,"available":true,"health_state":"closed","predicted_correctness":null,"prediction_scope":"original_qwen_reference_only","estimated_latency_ms":950,"measured_latency_ms":null,"rejection_reasons":[],"selected":true}]}}\n\n',
    'id: 4\nevent: graph.compiled\ndata: {"execution_id":"22222222-2222-2222-2222-222222222222","conversation_id":"33333333-3333-3333-3333-333333333333","sequence":4,"kind":"graph.compiled","timestamp":"2026-12-06T10:00:00Z","payload":{"execution_id":"22222222-2222-2222-2222-222222222222","revision":0,"parallel_branches":false,"nodes":[{"id":"analyze","label":"Input Analysis","node_type":"input","component":"input_analyzer","status":"completed","revision":0,"dependencies":[]},{"id":"route","label":"Adaptive Router","node_type":"router","component":"capability-adaptive","status":"completed","revision":0,"dependencies":["analyze"]},{"id":"generate","label":"Model Inference","node_type":"model","component":"cloud-fast-gemini","status":"running","revision":0,"dependencies":["route"]}],"edges":[{"source":"analyze","target":"route"},{"source":"route","target":"generate"}]}}\n\n',
    'id: 5\nevent: response.delta\ndata: {"execution_id":"22222222-2222-2222-2222-222222222222","conversation_id":"33333333-3333-3333-3333-333333333333","sequence":5,"kind":"response.delta","timestamp":"2026-12-06T10:00:00Z","node_id":"generate","payload":{"text":"Exact answer: 221"}}\n\n',
    `id: 6\nevent: execution.completed\ndata: {"execution_id":"22222222-2222-2222-2222-222222222222","conversation_id":"33333333-3333-3333-3333-333333333333","sequence":6,"kind":"execution.completed","timestamp":"2026-12-06T10:00:01Z","payload":{"answer":"Exact answer: 221 for ${prompt.replaceAll('"', '')}","verification":{"status":"exact_verified","route_success_estimate":null,"route_estimate_scope":"original_qwen_reference_only","evidence_sufficiency":"not_applicable","calibrated_answer_confidence":null,"explanation":"Matched SymPy","findings":[],"wall_ms":3.1},"telemetry":{"models_used":["gemini:gemini-2.5-flash-lite"],"tools_used":["sympy"],"routing_policy":"capability-adaptive","verification_status":"exact_verified","escalation_count":0,"total_wall_ms":420,"ttft_ms":110,"load_ms":null,"generation_ms":410,"retrieval_ms":null,"verification_ms":3.1,"input_tokens":14,"output_tokens":9,"strong_model_calls":0,"cost_usd":null,"cost_estimated":false,"termination_reason":"completed_verified"}}}\n\n`,
  ].join('')

test('homepage opens directly into assistant and streams execution transparency across viewports', async ({
  page,
}) => {
  await page.route('**/api/assistant/status', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        backend_available: true,
        live_inference_available: true,
        vision_available: true,
        audio_available: false,
        embedding_available: true,
        nli_available: true,
        trained_estimators_available: true,
        models: [
          {
            id: 'cloud-fast-gemini',
            model_name: 'gemini-2.5-flash-lite',
            provider: 'gemini',
            tier: 'tier1_fast',
            modalities: ['text'],
            task_categories: ['general_qa'],
            context_limit: 1000000,
            max_output_tokens: 2048,
            estimated_latency_ms: 950,
            measured_latency_ms: null,
            available: true,
            supports_streaming: true,
            calibrated_routing_supported: false,
            limitations: [],
          },
        ],
        tools: [],
        provider_health: [],
      }),
    }),
  )
  await page.route('**/api/assistant/session', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        authenticated: true,
        workspace_id: 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
        guest: true,
      }),
    }),
  )
  await page.route('**/api/assistant/conversations', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([
        {
          id: '33333333-3333-3333-3333-333333333333',
          title: 'Calculate 17 * 13',
          summary: null,
          context_tokens_used: 9,
          created_at: '2026-12-06T10:00:00Z',
          updated_at: '2026-12-06T10:00:00Z',
        },
      ]),
    }),
  )
  await page.route('**/api/assistant/documents', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '[]' }),
  )
  await page.route('**/api/assistant/conversations/*/messages', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([
        {
          id: 'm1',
          conversation_id: '33333333-3333-3333-3333-333333333333',
          role: 'user',
          content: 'Calculate 17 * 13',
        },
        {
          id: 'm2',
          conversation_id: '33333333-3333-3333-3333-333333333333',
          role: 'assistant',
          content: 'Exact answer: 221',
          execution_id: '22222222-2222-2222-2222-222222222222',
        },
      ]),
    }),
  )
  await page.route('**/api/assistant/chat', async (route) => {
    const req = route.request().postDataJSON() as { prompt: string }
    await route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: sseBody(req.prompt),
    })
  })

  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/')
  await expect(page.getByLabel('Ask NeuroRoute')).toBeVisible()
  await expect(page.getByText('1 models ready')).toBeVisible()

  await page.getByLabel('Ask NeuroRoute').fill('Calculate 17 * 13')
  await page.getByRole('button', { name: 'Send' }).click()
  await expect(page.getByText('Exact answer: 221', { exact: true })).toBeVisible()

  // Expand inline execution panel and verify 6 stages, inline DAG, 7 decisions, and routing
  await page.locator('.nr-inline-exec-bar .nr-exec-pill').first().click()
  await expect(page.getByText('1. Input Analysis')).toBeVisible()
  await page.getByRole('tab', { name: 'Graph DAG' }).click()
  await expect(page.locator('.react-flow')).toBeVisible()
  await page.screenshot({ path: '../.runtime/studio-playwright/inline-dag-desktop.png', fullPage: false })
  await page.getByRole('tab', { name: '7 Decisions' }).click()
  await expect(page.getByText('1. Which model should run?')).toBeVisible()
  await page.getByRole('tab', { name: 'Routing & Models' }).click()
  await expect(page.getByText('Calibrated Answer Confidence')).toBeVisible()

  await page.getByRole('button', { name: 'Inspector', exact: true }).first().click()
  await expect(page.getByText('Execution Inspector')).toBeVisible()
  await page.getByRole('tab', { name: 'Routing', exact: true }).click()
  await expect(page.getByText('phase2b-models-v1', { exact: true })).toBeVisible()

  // Check responsive viewports with zero horizontal overflow
  for (const [width, height] of [
    [360, 740],
    [390, 844],
    [768, 1024],
    [1024, 768],
    [1440, 900],
  ]) {
    await page.setViewportSize({ width, height })
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    )
    expect(overflow).toBe(false)
  }
})
