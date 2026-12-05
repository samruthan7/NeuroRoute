# NeuroRoute implementation plan

Phase 0 · 1 December 2026 · SNH-AI-02

## Environment verification

| Check | Result |
| --- | --- |
| Repository | Authoritative workspace verified at C:/dev/NeuroRoute |
| Master build guide | All 25 pages are extractable from docs/NeuroRoute_Master_Build_Guide.pdf. Its SHA-256 matches the fully reviewed original |
| Native development tools | Python 3.12.6, uv 0.12.5, Node.js 24.21.0, npm 11.19.0 via `npm.cmd`, Git 2.55.0.windows.4 |
| Ollama | Local client and server 0.40.19. `/api/version`, `/api/tags` and `/api/ps` responded on `127.0.0.1:11434` after the local socket check was approved outside the sandbox. Five models listed, zero resident at probe time. The three supplied `OLLAMA_*` tuning variables exist at user scope. The final Phase 0 probes check generation and observed residency. Effective parallelism and Flash Attention require separate evidence |
| Ollama tags | `qwen2.5:1.5b`, `qwen2.5:7b`, `qwen2.5-coder:7b`, `all-minilm:l6-v2`, `qwen3.8:27b`. Start with the first two generation models and MiniLM. The coder model is optional and the 27B model is excluded from the initial route catalog |
| Hardware | AMD Ryzen 7 7445HS with Radeon 740M, six physical cores and 12 logical processors confirmed. Usable physical RAM 15.23 GiB. NVIDIA RTX 3050 6GB Laptop GPU with 6,144 MiB VRAM confirmed |

## Hardware benchmark review

The authoritative CSV has four observations, one cold and one warm per primary model. All runs used 46 input tokens.

| Model and state | Total (s) | Load (s) | Output tokens | Generation tokens/s |
| --- | ---: | ---: | ---: | ---: |
| 1.5B cold | 5.48 | 3.25 | 205 | 98.72 |
| 1.5B warm | 2.18 | 0.01 | 215 | 100.02 |
| 7B cold | 14.04 | 7.69 | 116 | 19.17 |
| 7B warm | 6.12 | 0.01 | 116 | 19.22 |

Cold-to-warm total gaps are 3.30 s and 7.92 s. Loading accounts for about 59% and 55% of cold totals. The 1.5B output length changed between states, so total gaps include work beyond loading. Switching costs, variance and quality require separate experiments.

## PostgreSQL verification

Psycopg authenticated after IPv6 DNS resolution and TCP connection. PostgreSQL 17.12 reported the postgres database, a read-only transaction, TLS 1.3 and pgvector 0.8.2. The probe used the migration URL in memory and issued read-only queries. Phase 1 provisions and tests the restricted runtime role after approval.

## Technology decisions

Use Python 3.12 and uv for a locked backend and offline ML environment. FastAPI, Pydantic, asyncio and httpx provide the service boundary and adapters. NetworkX validates DAGs and supplies dependency information. The custom executor handles scheduling, budgets and revision state. Use Ollama, MiniLM and restricted SymPy for the core components. Start verification with structured symbolic and citation checks. Evaluate a quantized CPU ONNX DeBERTa NLI verifier on validation data before enabling it. Use Psycopg, Alembic, Supabase PostgreSQL and pgvector for storage. Use NumPy, pandas, scikit-learn and trusted joblib artifacts for CPU-based training. Use Next.js, TypeScript, Tailwind, React Flow and Recharts for the research workspace. Pin tested application dependencies during the applicable phase and use pytest, Playwright and GitHub Actions for verification. See [architecture and repository layout](ARCHITECTURE.md).

## ML training and evaluation

Phase 2 learns from the fast and strong generation routes available after Phase 1. During Phase 3 and Phase 4, collect eligible development outcomes as retrieval, symbolic and verification routes become executable. Until a new route has enough real labels, use explicit eligibility rules and identify its prediction status as unavailable. Keep the original group assignments when adding routes and freeze the expanded artifacts before Phase 5A.

1. Version a task and scoring manifest. Start with 10 development examples for a throughput and scoring pilot, then expand to 50 and 150 when measured throughput permits. Assign groups and store split IDs before expanding questions to routes. Aim for a stratified 60/20/20 group split where feasible. Keep related question families, reused documents and near-duplicates together, and reserve test groups outside development. Check provenance and licenses before adopting GSM8K, SQuAD, HotpotQA or other external tasks. Include synthetic authorized documents and record prompt, rubric and source versions.
2. Checkpoint each real eligible route outcome using a stable identity built from dataset, question, route, configuration digest, execution regime and repeat. Persist completed rows atomically and resume missing rows. Keep failures, timeouts, abstentions and ineligible cases distinguishable. Keep answer keys in the scorer only. Use numeric equality or bounded symbolic equivalence for math, normalized exact match and token F1 where appropriate for QA, and answer correctness plus citation support for document QA. Use blinded adjudication for ambiguous cases. Attempt every eligible candidate where throughput permits. Track missing outcomes and avoid imputing counterfactual successes.
3. Train a route-conditioned logistic regression on binary scored outcomes using input length, digit/operator density, document presence/scope, lightweight task features and route identity. Add semantic features only when useful and when their runtime latency is charged to the policy. Fit preprocessing on training data only. Exclude output, observed usage, verifier signals and answer metadata from pre-route features. Compare with a majority/route prior, rule-based router and a random forest when data supports it. Evaluate gradient boosting only if warranted by validation. Save trusted artifacts with data hash, feature/route schema, split manifest, seed and dependency versions.
4. Start with a residency-conditioned timing baseline and add a learned CPU quantile predictor using model identity, available pre-dispatch lengths, residency and queue state. Estimate load, generation and end-to-end latency with calibration of empirical interval coverage and errors. Predict token demand separately, representing unsupported resource estimates explicitly. Exclude post-dispatch measurements from decision-time features. Use conservative feasibility margins and compare the learned predictor against grouped medians/quantiles.
5. Use group-disjoint validation for calibration and operating-point selection. With enough outcomes, calibrate route probability with sigmoid calibration and evaluate Brier score, log loss, reliability and discrimination. Use grouped cross-fitting or dedicated disjoint calibration and selection subsets. With sparse outcomes, return labeled scores or null probability. Fit a separate post-answer confidence model on validation-compatible verification and execution signals once enough independently scored outcomes exist. Select early-stop and abstention policies using validation risk–coverage curves. Record signal availability and thresholds. [scikit-learn probability calibration](https://scikit-learn.org/stable/modules/calibration.html)
### Five benchmark configurations

| Configuration | Execution policy |
| --- | --- |
| Fixed 1.5B inference | One fixed Qwen2.5 1.5B generation path |
| Fixed 7B inference | One fixed Qwen2.5 7B generation path, the primary comparator |
| Rule-based routing | Frozen task, resource and budget rules choose the route |
| Confidence-based cascade | Start with 1.5B and escalate on a frozen validation-selected confidence or verification threshold. Disable learned routing |
| Full NeuroRoute adaptive routing | Learned route-conditioned prediction, budget-aware selection, verification and bounded revision |

Freeze grouped held-out tasks, sample size, rubric, seeds, versions, thresholds and the primary mixed-residency workload before opening test outcomes. Pair all configurations on the same tasks with comparable hardware, authorized context access, decoding, timeout and token limits. Counterbalance configuration order and repeat a prespecified subset. Run cold trials from an empty resident set, warm trials after unscored priming, and mixed trials against the same predeclared request sequence and initial state, allowing each policy to determine subsequent residency. Record actual residency before dispatch and report switch cases within mixed workloads. Charge all queueing, routing, verification and escalation to end-to-end wall time.

Report mean and p50/p95 end-to-end latency, overall and per-category accuracy, strong-model calls per attempted task, escalation and abstention rates, answer coverage, selective accuracy and available token counts. Score failures, timeouts and abstentions as incorrect for overall accuracy. Include all attempted tasks in wall-time and invocation analyses. Report missing telemetry and infrastructure-invalid blocks separately using preregistered rerun rules. Report Brier score and expected calibration error (ECE) separately for route and answer confidence using frozen bins, with denominators and probability availability. Compute paired 95% confidence intervals by bootstrapping task groups, preserving paired repeats and regime structure. Show latency, accuracy and strong-model-call Pareto fronts by regime. Ablate learned routing, residency, verification and escalation under matched conditions, and report recorded counterfactuals only where outcomes exist.

| Outcome vs. fixed 7B | Minimum hypothesis | Stretch hypothesis |
| --- | --- | --- |
| Mean latency reduction | At least 20% | 40–50% |
| Overall accuracy degradation | At most 5 percentage points | At most 2 percentage points |
| Strong-model invocation reduction | At least 25% | At least 50% |
| Post-answer ECE | Report measured value when available | At most 0.08 |

Compute relative reductions as (fixed 7B mean minus adaptive mean) divided by the fixed 7B mean. Count all dispatched strong-model calls including retries. Assess the minimum targets on the preregistered mixed workload and require paired bounds to support all three thresholds before declaring the gate established. Report inconclusive comparisons explicitly. All targets are hypotheses. Keep answer keys, outcome-derived features and held-out groups outside fitting, threshold selection and debugging. Use a fresh held-out set after material changes to a tested protocol. Evaluate offline challengers on a separate promotion set and retain versioned artifacts for rollback.

## Phase acceptance gates

| Phase | Deliverable and gate |
| --- | --- |
| 0 · Architecture review | Read guide, inventory repository and hardware, verify tools and model availability, document CSV/database status, and deliver the four Phase 0 documents. Obtain explicit approval before Phase 1 |
| 1 · Foundation | Scaffold typed interfaces and startup config. Verify bounded real fast and strong adapters on at least five sample requests each across the 10-question development pilot. Generate checkpointed JSONL baselines and measured telemetry. Pass invalid-config, adapter-timeout and usage checks. Verify DB authentication/TLS/vector, migrate application schema using the migration identity, and prove restricted runtime role and two-owner isolation |
| 2 · Routing ML | Reproduce grouped splits and typed feature/model contracts on real outcomes. Compare correctness, latency and token predictions with baselines on validation data. Demonstrate feasibility checks, deterministic policy with fallback, Pareto pruning, residency-aware estimates and honest calibration state. Establish measured throughput before expanding from 10 to 50 and then 150 |
| 3 · Dynamic execution | Show three distinct request-dependent live DAGs covering real LLM, retrieval/embedding and symbolic work. Validate component types and dependencies, thread/process resource limits, budgets and cancellation. Persist graph versions and prove ordered SSE replay and visible failures |
| 4 · Verification and revision | Show a real failed verifier triggering a persisted new graph revision, and successful early stopping or explicit abstention as appropriate. Test incorrect math, weak citations, insufficient budget, timeouts and maximum attempts/revisions. Report separate route and answer confidence provenance. Persist owner-scoped feedback and verify an offline challenger entry point |
| 5A · Evaluation | Run frozen paired held-out evaluation and ablations, reproduce summary from raw evidence, and measure against the approved gain and quality criteria. Report uncertainty and actual failures. A missed or inconclusive target leaves the measurable-improvement requirement open |
| 5B · Research UI | Display live graph, revision history, confidence provenance, run history, route explorer and measured benchmark results. Verify desktop/mobile, three live paths, streaming reconnect, loading/error and unknown metric states with Playwright |
| 6 · Release | Verify authorization, quotas, safe inputs, CI and fresh-clone reproduction. Verify deployment smoke tests and rollback steps if deploying. Publish documented evidence and competition materials. If hosted inference is unavailable, verify reproducible local live demo and label any hosted results as recorded |

Each transition requires explicit approval. The guide's six-day schedule is a planning assumption. Prioritize core gates and leave vision, audio, reranking and hosted deployment conditional on time and verified capacity.

## Risks and owner actions

| Risk or blocker | Resolution |
| --- | --- |
| Limited VRAM and high switch cost | Serialize Ollama work, profile both switch directions, account for residency and avoid the 27B model in initial scheduling |
| Unknown effective server tuning | Verify effective concurrency and residency behavior with local measurements during Phase 1 |
| Sparse labels or limited throughput | Use staged collection, validation fallback and reproducible uncertainty estimates. Leave improvement open if the held-out sample is underpowered |
| Direct database reachability on this host | Diagnose DNS, IPv6, authentication and TLS separately once the DSN is available. Check supported connection options if needed |
| Verifier false positives and untrusted sources | Require bounded exact checks or citation support by task, validate verifier errors and retain independent ground-truth scoring |
| Public demo depends on model reachability | Keep a native Windows live demo reproducible. Use recorded results if public inference is unsupported and label their provenance |

Explicitly approve Phase 1 when ready. See the [requirements traceability matrix](REQUIREMENTS_TRACEABILITY.md).
