# Phase 2D production routing integration

1 December 2026 · SNH-AI-02 · Development engineering verification

The existing loopback backend now accepts routed requests. The capability policy is the default. Fixed Qwen baselines, explicitly authorized experimental learned routing, and capability with shadow scoring share the typed registry. The dispatcher runs a single registered component, enforces the remaining request deadline and token cap, and persists actual attempts alongside versioned predictions.

[API contract](API_ROUTING_CONTRACT.md) · [Runtime integration](ROUTING_INTEGRATION.md) · [Champion and challenger](CHAMPION_CHALLENGER.md)

## Artifacts and security

Startup loaded the reviewed Phase 2B correctness and latency pipelines and the Phase 2C warm execution pipeline. Loading checks source-pinned hashes, the training manifest and feature schema, the Phase 2C policy configuration, compatible versions and expected pipeline steps. The classifier uses raw correctness estimates. A missing or incompatible bundle exposes a degraded status and leaves the capability path available when the request constraints can be verified.

The migration command applied both additive revisions through 0003_dispatch_revision. The existing private runs table stores decision history under forced owner RLS. The runtime has column updates for routing and the four component metadata fields used for a dispatch revision. It cannot change owner or request identity and cannot delete or truncate run rows. A read-only session confirmed TLS for the restricted runtime identity. It reconciled 310 earlier development executions and found zero reserved run keys and zero benchmark results for the 30 held-out task IDs. [Database verification (source reference)](PUBLIC_RELEASE.md#omitted-material)

## Observed API behavior

| Request | Live HTTP status and evidence |
| --- | --- |
| GET /healthz and GET /readyz | 200. Backend started and readiness reported PostgreSQL, primary Ollama tags and dispatcher ready. |
| GET /api/v1/models/status | 200. Learned artifacts validated and available. |
| GET /api/v1/routing/policies | 200. All five modes listed and capability marked default. |
| POST /api/v1/routing/preview | 200. The example shadow preview selected symbolic twice using the same observation. |
| POST /api/v1/runs | 202. The fixed-fast example returned a run ID and queued status. |
| GET /api/v1/runs/{run_id} | 200. The fixed-fast example completed. |
| GET /api/v1/runs/{run_id}/routing | 200. The response contained the original and pre-dispatch choices. |
| GET /api/v1/runs/{run_id}/telemetry | 200. One real Qwen2.5 1.5B attempt with provider tokens. |
| Learned preview from the second owner | 403. Direct learned mode was outside that owner's allow-list. |
| Run, routing and telemetry queried from the second owner | 404 on all three. |

[Redacted live requests and responses (source reference)](PUBLIC_RELEASE.md#omitted-material)

## Live development protocol

The panel uses twelve distinct development groups, selected by ordinal and task ID across arithmetic, algebra, logic, structured interpretation and evidence-grounded categories, then two unused groups for two-token cap tests. The four modes use matched text, symbolic input where eligible, and budget per task. The first six tasks execute grouped by policy. The remaining six interleave policy order with a deterministic rotation. A separate shadow sample uses an eligible arithmetic task, a logic task and an evidence-grounded task. The runner records actual order, ingress and terminal status, output scoring, observed residency, provider load and both client and server wall time. The sample uses previously exposed development data and the observed starting residency can differ across paired runs.

```powershell
uv run --locked python -m alembic upgrade head
$env:NEUROROUTE_LIVE_TESTS = '1'
uv run --locked pytest -q
uv run --locked python -m benchmarks.runner.phase2d --output .runtime/phase2d-replay.jsonl
uv run --locked python -m benchmarks.runner.phase2d_summary .runtime/phase2d-replay.jsonl .runtime/phase2d-summary.json
```

Run verification against the loopback server with the existing isolation-a test owner allow-listed for direct learned selection. Use a new replay output path. The versioned artifacts contain public development prompts and actual API responses. They omit bearer credentials and owner IDs.

## Development results

The 51 submissions produced 49 completed executions and two learned abstentions with HTTP 422. Both abstentions used a two-token cap, for which learned Qwen correctness estimates are unavailable. Six accepted runs at that cap reported token counts. Their maximum was two. The two live 100 ms preview probes returned HTTP 504. Queue expiry and in-flight cancellation with a retained provider reservation were exercised by deterministic tests.

| Mode | Correct / submitted | Completed | Actual route counts | Median server wall, completed | Median client wall, all submissions |
| --- | --- | --- | --- | --- | --- |
| Fixed 1.5B | 4/12 | 12 | 12 fast | 4.17 s | 5.33 s |
| Fixed 7B | 3/12 | 12 | 12 strong | 13.34 s | 14.74 s |
| Capability | 7/12 | 12 | 4 symbolic, 8 fast | 6.98 s | 8.62 s |
| Learned | 7/12 | 10 | 4 symbolic, 5 fast, 1 strong | 3.96 s | 5.33 s |
| Shadow | 2/3 | 3 | 1 symbolic, 2 fast | 4.16 s | 5.39 s |

Across ten tasks both adaptive modes executed, the selected components agreed on nine and differed on one. The median observed learned-minus-capability server wall difference was −167 ms. On garden-rules-01, both answers passed the rubric. Learned selected strong and completed in 4.11 s. Capability selected fast and completed in 11.07 s. Separate executions had different residency conditions. The three shadow snapshots agreed on every choice and had zero differences in selected-route correctness, latency and compute predictions. Median shadow-only policy overhead was 0.033 ms. Each shadow run recorded one computational attempt.

The panel started with an observed empty resident set. The dispatcher persisted 40 revalidations and kept the original route on each. A deterministic dispatcher test covered execution after switching the selected route before dispatch.

| Provider observation | Count | Median Ollama load |
| --- | --- | --- |
| 1.5B warm | 19 | 7.31 ms |
| 1.5B switching | 7 | 6.15 s |
| 1.5B cold | 1 | 4.60 s |
| 7B warm | 6 | 8.74 ms |
| 7B switching | 7 | 9.42 s |

The first smoke replay encountered HTTP 500 during response serialization after an accepted run had been written. The response now maps the stored ID to run_id, and live idempotency coverage passed. The final panel used the corrected backend and recorded zero HTTP 500 responses.

[Raw development runs and request order (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Versioned statistics and exact task IDs](../artifacts/phase2d/v1/summary.json)

## Acceptance gates

| Gate | Result and evidence |
| --- | --- |
| 1. Backend startup | Passed. Loopback health and readiness returned HTTP 200. |
| 2. Trusted artifacts | Passed. Three trusted pipelines loaded and existing prediction-reproduction tests passed. |
| 3. Capability mode | Passed. Twelve live executions completed. |
| 4. Learned mode | Passed. Ten live executions completed. Two restrictive requests abstained. |
| 5. Fixed baselines | Passed. Both primary Qwen routes completed twelve executions each. |
| 6. Symbolic | Passed. Capability and learned mode each completed four eligible symbolic runs. |
| 7. Shadow | Passed. Three independent challenger decisions persisted with one computational attempt per run. All three agreed. |
| 8. Preview | Passed. Live preview returned HTTP 200. The transport test observed metadata reads only. |
| 9. Runtime state | Passed. Live residency and provider load were recorded. A deterministic test verified stale observations are excluded. |
| 10. Deadline and tokens | Passed. Live HTTP 504 probes, quota observations and deterministic queue, cancellation and overrun tests passed. |
| 11. Persistence | Passed. Owner-scoped decisions, revisions and measured attempts were fetched from the live API. |
| 12. Owner isolation | Passed. Two owners were checked via the API and forced RLS under the restricted runtime identity. |
| 13. Bounded fallback | Passed. Forty live revalidations and deterministic replacement, timeout and cancellation checks. Natural route replacement was unobserved in the panel. |
| 14. Development panel | Passed. Twelve tasks, four comparative modes, three separate shadow submissions and two deadline probes. |
| 15. Test suite | Passed. 79 passed, zero failed, zero skipped with live integration enabled. Ruff lint and formatting passed. Existing sklearn replay emitted six warnings. Optional mypy remains unverified under Windows Application Control. |
| 16. Held-out isolation | Passed. All 30 held-out tasks have zero route outcomes. The panel and the prior reserved identities were independently checked. |

The development results leave learned superiority and adaptive latency improvement unresolved. The current loopback process has the existing isolation test owner enabled for explicit learned verification. A normal startup with an empty allow-list preserves capability as default and keeps direct learned selection disabled. No additional setup is needed to review the artifacts. Phase 2D received engineering acceptance on 2 December 2026. Phase 3 remains gated on explicit approval.

## Scope and limitations

Routing operates on the current component catalog, CPU lexical features and a typed symbolic request. A residency-aware envelope helps screen explicit latency constraints. Queue admission and hard deadlines remain independent of that envelope. Revalidation can change a pending dispatch once. After inference begins there is no second route execution. The dispatcher records shadow predictions without measuring a second execution. Model switching observations come from the provider, and the protocol does not force an empty cache between workload blocks.

Database finish duration is available in correlated server completion logs. The persisted server wall clock stops before final commit. Parsing, ingress and authentication are measured together. Client wall time includes polling and transport. Real-time provider queue depth, per-request GPU memory, energy and monetary cost are unavailable. The learned policy remains experimental, and held-out accuracy and latency improvement remain open. Phase 3 graph execution and Phase 4 answer verification remain at their approval gates.

## Files

- Routing implementation and types in backend/app/routing, with changes to app startup, API middleware and endpoints, configuration, run dispatch, Ollama handling, schemas and database access.
- Owner-scoped migrations 0002_routing and 0003_dispatch_revision.
- Phase 2D unit and live integration tests and the development replay and summary runners.
- The four Phase 2D documents, README, project status, architecture and requirements traceability.
- Versioned Phase 2D database verification, development responses and aggregate metrics.
