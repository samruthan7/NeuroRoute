# NeuroRoute requirements traceability

## Production AI Assistant Mapping (December 2026)

| Requirement | Assistant Surface & API | Execution & Verification Evidence |
| --- | --- | --- |
| R1 · Multiple components | `/`, `/api/v1/assistant/status`, `backend/app/providers/`, `backend/app/tools/` | Tier 0 tools (SymPy, calculator, unit converter, datetime, structured data, document extract) + provider-neutral LLM/Vision/Audio/Embedding adapters + CPU NLI |
| R2 · Dynamic routing | `Execution Inspector → Routing`, `backend/app/agent/analyzer.py`, `router.py` | Integrates Phase 2B/2C estimators (`correctness.joblib`, `latency.joblib`) alongside capability routing, operating modes (`fast`/`adaptive`/`thorough`), and circuit-breaker health |
| R3 · Confidence & verification | `Execution Inspector → Verification`, `backend/app/agent/verifier.py` | Exact math residual, JSON schema, citation provenance, CPU DeBERTa NLI, and abstention; `calibrated_answer_confidence` stays `null` (`Unavailable`) |
| R4 · Cost & latency tracking | `Execution Inspector → Telemetry`, `/analytics` | Measures wall time, TTFT, load/generation/retrieval/verification durations and tokens where exposed by the provider |
| R5 · Automatic escalation | `Execution Inspector → Timeline & Graph`, `backend/app/agent/orchestrator.py` | Bounded symbolic correction, larger-model retry, additional retrieval, and provider fallback with persisted graph revisions |
| R6 · Measurable improvement | `/evaluation`, `benchmarks/runner/prod_eval.py` | Preserves frozen Phase 5A held-out results (R6 remains open) and adds separately versioned `neuroroute-prod-v1` runner |

### Hosted Production Acceptance & Evaluation (December 6, 2026)

- **Production URLs:** Frontend `https://neuro-route-orpin.vercel.app` (Vercel) · Backend `https://neuroroute-api-o2yd.onrender.com` (Render Free Docker) · Inference Cloudflare Workers AI (`@cf/meta/llama-3.1-8b-instruct-fast`, `@cf/meta/llama-3.3-70b-instruct-fp8-fast`, `@cf/meta/llama-3.2-11b-vision-instruct`, `@cf/openai/whisper`, `@cf/baai/bge-small-en-v1.5`) · Database Supabase PostgreSQL + `pgvector` (forced RLS, `0006_durable_quotas`, `sslmode=verify-full` via `Supabase Root 2021 CA`).
- **Live Hosted Verification:** Anonymous guest sessions (`guest_a` / `guest_b` with `404` cross-owner isolation), streaming text (`llama-3.1-8b-instruct-fast` and `llama-3.3-70b-instruct-fp8-fast`), multi-turn memory, persistent isolated `sympy` & `calculator` (`exact_verified`, warm math end-to-end `2.7s`), `unit_converter`, BGE-small-en-v1.5 384-dim document upload & `pgvector_cosine` retrieval (`similarity=0.887`, versioned space `cloudflare:cf-baai-bge-small-en-v1-5:d384`, verified `evidence_supported` via `citation-lexical-overlap`), `@cf/openai/whisper` audio transcription, `preview_only` graph compilation, and durable atomic Supabase daily quotas (`9,000` global Neurons/day safety cap, `40` requests/guest/day) all succeeded without any laptop dependency.
- **Hosted `neuroroute-prod-v2` (12 tasks, 3 policies):**
  - `adaptive`: **10/12 (83.3%, Wilson 95% CI [0.552, 0.953])**, `exact_verified=3`, `strong_calls=1`, `mean_wall_ms=3908.6 ms` (49.5% faster than `fixed_strong`, 90.9% fewer strong calls), `escalations=2`.
  - `fixed_fast`: **11/12 (91.7%, Wilson 95% CI [0.646, 0.985])**, `exact_verified=3`, `strong_calls=0`, `mean_wall_ms=4068.7 ms`, `escalations=2`.
  - `fixed_strong`: **9/12 (75.0%, Wilson 95% CI [0.468, 0.911])**, `exact_verified=2`, `strong_calls=11`, `mean_wall_ms=7735.4 ms`, `escalations=2`.
  - **R6 remains open** (overlapping Wilson 95% CIs across `n=12` tasks; historical Qwen-trained estimator scores remain marked `original_qwen_reference_only`).
- **Hosted Free-Tier Limitations:** Local DeBERTa NLI is disabled (`NEUROROUTE_ENABLE_NLI=false`) to fit Render Free's 512 MB RAM cap; `@cf/meta/llama-3.2-11b-vision-instruct` requires one-time `"prompt": "agree"` license acceptance on the operator's Cloudflare account; Render Free spins down after 15 minutes of inactivity (~40–60s cold start, handled by bounded frontend retries).

## Final demo entry points

| Requirement | Live Studio view | Recorded evidence and acceptance scope |
| --- | --- | --- |
| R1 | Overview registry, Playground direct model runs, exact graph, evidence inspector and NLI readiness | Real Qwen 1.5B/7B, SymPy, MiniLM and CPU NLI live checks. |
| R2 | Routing Intelligence and Graph Studio expose candidates, resource feasibility, selection and the DAG | Capability stays the default. The trained challenger executed in the Phase 4 development panel and the Phase 5A policy comparison. Fresh learned-policy execution depends on the owner allowlist. |
| R3 | Verification Inspector shows findings and the final action | Route predictions estimate candidate correctness. The answer reliability field remains unset and semantic acceptance stays disabled. |
| R4 | Resource Analytics separates graph lifetime, provider load, generation, verification, tokens, compute proxies and host observations | Energy and monetary cost remain unavailable. |
| R5 | Escalation Timeline and graph revision selector | Recorded Phase 4 cases show actual symbolic correction, a Qwen size retry and an evidence retry. Stochastic reruns may follow a different branch. |
| R6 | Public `/evaluation` and authenticated Benchmark Laboratory | All five frozen policies and paired uncertainty. Statistical superiority was not established and R6 performance acceptance remains open. |

Phase 6 preserves the approved R1–R5 computation, policy, telemetry and recovery behavior. Release gates track configuration, authorization, bounded resource use and operational reproducibility separately from performance acceptance. The original joint hypothesis was unmet and R6 stays open. [Release gates](PHASE_6_REPORT.md)

## Phase 5B Studio evidence

| Requirement | Studio surface |
| --- | --- |
| R1 | Registry and dispatch availability on Overview. Programmable typed inputs and fixed model execution in Playground. |
| R2 | Capability routing by default, visual DAG and recorded structured candidate decisions. |
| R3 | Route estimates, verifier outcomes and retrieval cosine similarity are displayed as separate signals. Standalone CPU NLI reports worker readiness. Numerical answer reliability remains unset and semantic acceptance remains disabled. |
| R4 | Node, provider and journal timings and reported tokens. Resource Analytics displays live host CPU, RAM and available NVIDIA measurements separately, while Benchmark Laboratory retains historical host samples. |
| R5 | Replay of automatic revision events, retained nodes, budget decisions and final status. |
| R6 | Owner-scoped aggregates preserve original primary findings and separate ablation recovery. The original joint target was unmet and R6 remains open. |

Final credential-backed verification covered the running Windows resource sampler, initialized CPU NLI worker, live PostgreSQL retrieval score and historical null, cross-owner denial, and persistent history filters. The consolidated regression passed 178 cases and all seven authenticated browser cases passed. The original benchmark hypothesis and R6 status remain open. [Phase 5B acceptance evidence](PHASE_5B_REPORT.md)

Design and verification matrix for SpectoV National Hackathon 2026, AI Track, SNH-AI-02. The implementation and test paths below describe the final system. The Phase 1 evidence table records the foundation delivered so far.

| ID and requirement | Planned implementation | Planned automated verification | Acceptance criteria | Demonstration evidence |
| --- | --- | --- | --- | --- |
| R1 · Multiple real computational components and models | `backend/app/adapters/`, `retrieval/`, `execution/` | `backend/tests/integration/test_live_components.py` exercises both generation model tags, real embeddings/retrieval and restricted symbolic work | Both real generation tags return results. At least three computational component types execute across representative live graphs with typed outputs and telemetry | Saved live traces show component IDs, versions, answers, retrieval citations and math output. Phase 1 first adapter evidence, Phase 3 integrated gate |
| R2 · Dynamic computational routing | `backend/app/profiling/`, `routing/`, `graph/`, `execution/` | `backend/tests/unit/test_route_policy.py` and `test_graph_compiler.py` vary task, budget and residency, and check DAG validity. `backend/tests/integration/test_adaptive_routes.py` exercises live paths | Simple QA, document QA and math yield distinct valid executed graph shapes. At least one controlled budget or residency change affects candidate feasibility or selection and emits an auditable reason | Candidate decisions, graph JSON and real node events for three task types, plus a matched policy comparison. Phase 3 |
| R3 · Confidence estimation | `backend/app/routing/`, `verification/`, `ml/train/`, `ml/evaluate/` | `backend/tests/unit/test_confidence.py` checks schema, score/probability provenance, unavailable signals and early-stop thresholds. `ml/evaluate/` verifies grouped calibration metrics | Distinct route and answer confidence fields and provenance. Exact/evidence checks drive answer assessment. Claims of calibrated probability require held-out-from-fit validation evidence. Sparse cases surface scores or absent probabilities | Route estimates, verifier signals, reliability metrics and risk–coverage plots with sample counts. Phases 2 and 4 |
| R4 · Cost and latency tracking | `backend/app/telemetry/`, `adapters/`, `persistence/`, `execution/` | `backend/tests/unit/test_usage.py` checks units, null values and parallel wall time. `backend/tests/integration/test_live_telemetry.py` checks real provider fields and persistence | Each completed or failed attempt has measured timing and available usage. Record run wall time, queue time, loading separately from generation and tokens when available. Monetary cost and energy stay unknown unless supported by real evidence | Raw per-node and end-to-end measurements, cold/warm/switch summaries and explicit availability markers. Phase 1 foundation, Phase 3 full graph traces |
| R5 · Automatic escalation | `backend/app/execution/`, `graph/`, `routing/`, `verification/` | `backend/tests/integration/test_escalation.py` covers real verifier-triggered revision and separately labeled deterministic timeout and budget cases | An initial failed verification causes policy-driven compilation and execution of an allowed new revision. Early stop and abstention obey thresholds, deadlines, token budget and attempt/revision limits | A genuine failed check, reason code, parent/revised DAGs, actual retry/stronger output and final verified or abstained status. Phase 4 |
| R6 · Measurable improvement over a fixed inference pipeline | `benchmarks/runner/`, `benchmarks/reports/`, `ml/evaluate/` | `backend/tests/integration/test_benchmark_protocol.py` checks pairing, scoring and aggregation. The frozen live benchmark independently checks the gain and quality margins | Paired held-out comparison meets the approved latency gain and accuracy guardrail with supporting uncertainty bounds. Report other fixed and heuristic baselines, failures, coverage and sample size | Raw JSONL/CSV, frozen manifest and commands, reproducible report and ablation results. Phase 5A |

Use deterministic fakes for controlled automated cases and record real calls for live acceptance evidence. A skipped or blocked live check leaves its requirement open. Record the command, outcome, version and sanitized evidence for each requirement independently. The [implementation plan](IMPLEMENTATION_PLAN.md) defines the phase gates and measurement protocol.

## Phase 1 implementation evidence

| Requirement | Phase 1 evidence and remaining gate |
| --- | --- |
| R1 | Real Qwen 1.5B and 7B, MiniLM and isolated SymPy adapters are registered under versioned typed contracts. The pilot, live adapter tests, and API prove component execution. Representative end-to-end graphs remain in Phase 3. |
| R2 | The API dispatches a caller-selected fixed component. Profile-based selection, graph validation and candidate reasoning remain in Phase 3. |
| R3 | The API marks completed outputs as unverified and leaves route and answer confidence unavailable. Training and calibration evidence remain in Phases 2 and 4. |
| R4 | Versioned owner-scoped attempt records carry real wall, queue, load, prefill, generation, tokens, throughput and residency fields where available. The [Phase 1 report](PHASE_1_REPORT.md) links pilot and switching evidence. Full graph telemetry remains in Phase 3. |
| R5 | The dispatcher bounds retries and enforces execution deadlines. Verifier-triggered graph revision remains in Phase 4. |
| R6 | The two fixed baselines and deterministic scoring run on a 10-task development pilot with paired records and restart-safe collection. The frozen held-out performance comparison remains in Phase 5A. |

Phase 1 tests are in `backend/tests/unit/test_foundation.py` and `backend/tests/integration/test_live_foundation.py`. See the [Phase 1 report](PHASE_1_REPORT.md) for commands, observed statuses and acceptance checks.

## Phase 2A implementation evidence

| Requirement | Phase 2A evidence and remaining gate |
| --- | --- |
| R1 | The fixed Qwen routes and eligible SymPy route generated 115 real development outcomes. Phase 3 still covers representative executed component graphs. |
| R2 | A frozen route eligibility contract distinguishes unsupported symbolic tasks from completed, incorrect or failed executions. Dynamic route selection and graph decisions remain future work. |
| R3 | Grouped, source-isolated binary labels support later correctness estimation. Calibration, verification and answer confidence remain open. |
| R4 | Raw Phase 2A artifacts preserve owner-scoped run and attempt measurements. Repeated cold, warm and both switch directions were confirmed. Full graph telemetry remains in Phase 3. |
| R5 | Phase 1 deadline and retry behavior passed live regression. Verifier-triggered escalation remains in Phase 4. |
| R6 | The versioned 150-task manifest and 50-task paired development panel support a retrospective oracle. The matched held-out gain and quality guardrail remain open until Phase 5A. |

All 12 Phase 2A acceptance checks passed. See the [Phase 2A report](PHASE_2A_REPORT.md) for the artifact inventory, controlled measurements, limitations and test counts.
## Phase 2B implementation evidence

| Requirement | Phase 2B evidence and remaining gate |
| --- | --- |
| R1 | The frozen development panel records 240 Qwen outcomes and 25 successful SymPy runs. Separate serialized Ollama probes record 120 real MiniLM vectors and the effect on Qwen residency. |
| R2 | Typed pre-execution inputs, symbolic eligibility, and persisted learned estimators support an offline validation simulation. The live API continues to run caller-selected components. |
| R3 | Route-conditioned candidates compare uncalibrated success probabilities with an empirical prior on six development families. Calibration and answer confidence have separate phase gates. |
| R4 | Completed-run latency estimators compare with a residency median. Raw telemetry and component summaries cover loading, queue, prompt evaluation and generation, plus separate embedding overhead. The dimensionless cost proxy and direct API charge have separate definitions. |
| R5 | The existing dispatcher and isolated symbolic executor remain the execution boundary. Verifier-triggered graph revision remains a Phase 4 gate. |
| R6 | The offline simulation compares fixed routes, capability rules, learned selection and a retrospective oracle. Historical model-grouped timings are observational. The held-out gain and accuracy guardrail remain Phase 5A gates. |

The [Phase 2B report](PHASE_2B_REPORT.md) contains phase acceptance results, artifact links and the unresolved scientific questions.

## Phase 2C implementation evidence

| Requirement | Phase 2C evidence and remaining gate |
| --- | --- |
| R1 | Development replay uses recorded outcomes of both Qwen routes and bounded SymPy. Representative executed graphs remain a Phase 3 gate. |
| R2 | The offline, versioned policy records eligibility, predicted objectives, utility, Pareto membership, selection and reason codes. Runtime adaptive dispatch remains a Phase 2D gate. |
| R3 | Nested grouped calibration and reused validation support retaining raw route success estimates. The symbolic reliability estimate uses training evidence and has explicit uncertainty. Answer verification and confidence remain Phase 4 gates. |
| R4 | Three latency estimators compare completed-call predictions by residency. Predicted latency, raw wall timing, and the parameter-token budget proxy have distinct fields. Live graph telemetry remains a Phase 3 gate. |
| R5 | The offline policy checks hard capability and token constraints and predicted budget feasibility, and can abstain. Runtime deadline enforcement for adaptive dispatch remains a Phase 2D gate and verification-triggered escalation remains a Phase 4 gate. |
| R6 | Reproducible paired development comparisons, policy sensitivity and a retrospective oracle are available. The frozen test set has zero route outcomes. Held-out gains and the quality guardrail remain Phase 5A gates. |

[Phase 2C report, acceptance evidence and limitations](PHASE_2C_REPORT.md)

## Phase 2D routing integration

| Requirement | Phase 2D evidence |
| --- | --- |
| R1 | The routed API can dispatch either primary Qwen model and eligible SymPy operations. Fixed component access remains available. |
| R2 | Versioned capability, learned, fixed and shadow decisions are persisted with runtime state and bounded pre-dispatch revalidation. The full graph gate remains in Phase 3. |
| R3 | Candidate probability strategy and artifact identifiers are recorded. Answer verification remains in Phase 4. |
| R4 | Runs expose decision timings and measured component attempts. A bounded replay records client wall time and provider residency transitions. |
| R5 | Pre-dispatch infrastructure fallback is bounded to one revision. Answer escalation remains in Phase 4. |
| R6 | The Phase 2D replay uses development tasks. Performance acceptance remains in Phase 5A. |

[Phase 2D acceptance and measured evidence](PHASE_2D_REPORT.md)

## Phase 3 completion evidence

Phase 3 is complete and approved. The final live regression passed 87 tests with zero failures and zero skips. Phase 3 provides live R1, R2 and R4 evidence across five graph families, including Qwen generation, pgvector retrieval, node telemetry and persisted SSE replay. See [Phase 3 report](PHASE_3_REPORT.md).

## Phase 4 implementation evidence

| Requirement | Evidence |
| --- | --- |
| R3 · Confidence estimation | Versioned deterministic, provenance and NLI findings are separate from route estimates. Grouped challengers were evaluated on completed development answers. Serving answer reliability stays null. Semantic acceptance and calibration remain open. |
| R4 · Cost and latency tracking | Graph node telemetry continues to record observed runtime usage. Verifier wall time and the controlled CPU NLI cold and warm measurements are available. |
| R5 · Automatic escalation | Explicit model-first arithmetic can revise once to exact computation, reusing completed analysis and charging both checks to the original attempt budget. Evidence and larger-model escalation remain open. |
| R6 · Measurable improvement | The exploratory development reliability comparison does not establish overall accuracy or latency gains. The held-out performance gate is unchanged. |

See the [Phase 4 report](PHASE_4_REPORT.md) for the complete acceptance status.

## Phase 4 continuation evidence

- R3 has real synthetic NLI threshold and grouped risk–coverage evidence. The results support retaining conservative semantic acceptance and leaving numerical reliability unset.
- R5 includes an atomic PostgreSQL escalation request/revision boundary. Cancellation-first and revision-first orders preserve owner isolation, event order, and recovery checkpoints.
- R6's paired live comparison remains open. Recorded coverage for exact presentation normalization is 9 of 238, equal to the original policy.

See the [Phase 4 report](PHASE_4_REPORT.md) for outstanding gates and evidence references.

## Phase 4 restoration and evaluation

The restricted Session Pooler restored live recovery evidence for R5. The paired development evidence covers four policies. The learned-policy arm remains open, and held-out R6 evaluation remains reserved for Phase 5A. [Phase 4 gates](PHASE_4_REPORT.md)

## Gate 19 authorized challenger evaluation

R3 and R5 retain the existing verification and escalation behavior. The authorized challenger produced one verified answer, one abstention, and ten pre-dispatch infeasibility responses under the frozen budget. R6 development evidence includes all five policies and preserves the original four executed arms. Gate 19 remains partial because learned generation, retrieval and escalation could not run at the frozen cap. The held-out R6 evaluation remains reserved for Phase 5A. [Phase 4 report](PHASE_4_REPORT.md)

## Gate 19 predictor-compatible comparison

Gate 19 passed with all five policies executed under a matched development protocol. The original 64-token runs and outcomes remain archived as compatibility evidence. Actual learned generation and all three escalation mechanisms are represented in the v3 raw outcomes. The learned and capability verified arms both achieved 2/12 overall accuracy and 16.7% verified coverage. The held-out R6 performance gate remains reserved for Phase 5A. [Phase 4 report](PHASE_4_REPORT.md) · [Versioned comparison](../artifacts/phase4/paired-comparison-v3/paired.json)

The final live regression passed 153 tests. Phase 4 engineering gates are complete. The matched held-out R6 evaluation and its latency and accuracy criteria remain Phase 5A work.

Phase 4 has received final engineering approval. Phase 5A is ready for separate authorization, and the held-out performance gate remains pending.

## Phase 5A evaluation

| Requirement | Phase 5A evidence |
| --- | --- |
| R1–R2 | All five primary configurations recorded 30 terminal outcomes. Capability and learned graphs executed registered components and preserved graph and routing evidence. |
| R3 and R5 | Both verified arms accepted five correct answers, abstained on 25 tasks, and committed five additional-retrieval revisions each. The revisions recovered zero accepted correct answers. Numerical answer confidence remains unavailable. |
| R4 | All primary request wall times were observed. Provider load, prefill, generation and token measurements were reported separately, alongside 444 host samples. Energy and pricing remain unavailable. |
| R6 | The sealed primary comparison supported the strong-call savings threshold. Its point estimates missed the latency and accuracy thresholds, and the paired bounds did not establish the joint hypothesis. An infrastructure incident compromised the ablation wave. R6 remains open. |

Two offline replays matched, and the benchmark API passed live owner-isolation and provenance checks. The consolidated suite passed 163 tests. [Phase 5A report](PHASE_5A_REPORT.md)

The Phase 5A recovery completed all 85 originally specified ablation assignments under a separate prospective seal. It retained all original outcomes and the adverse primary finding. R3 and R5 retain conservative verification and bounded escalation. The recovered J arm made five revisions and recovered no accepted answers. R6 remains open because the original latency and accuracy criteria were unmet. Cross-wave ablation comparisons remain descriptive. [Recovery protocol](PHASE_5A_ABLATION_RECOVERY_PROTOCOL.md) · [Recovery evidence](../artifacts/phase5a/ablation-recovery-v1/summary.json)
