# Phase 1 computational foundation report

1 December 2026 · SNH-AI-02

## Implementation

- The FastAPI service exposes a fixed component registry and owner-scoped asynchronous runs. Local bearer tokens resolve to database-managed owner IDs. The authenticated principal supplies transaction-local RLS context. A reused idempotency key returns the existing run, and a changed payload returns 409.
- The registry supplies independent Qwen 1.5B and 7B generation capabilities, batched MiniLM embedding, and an isolated SymPy worker. A single dispatcher holds an operating-system checkout lock. Its shared Ollama permit and in-flight marker cover generation, unload requests, and embeddings. The symbolic worker is bounded to two concurrent processes and a five-second operation budget.
- The pilot manifest has 10 synthetic development tasks across text QA, mathematics and passage QA. The scorer alone uses the answer key. PostgreSQL stores every terminal result and attempt under stable dataset, route, model and configuration identities.
- The API serves `/api/v1` and the architecture's `/v1` alias. Local bearer provisioning is the Phase 1 trusted issuer. Documents and their pgvector integration enter with retrieval. This phase verifies that pgvector is available and persists standalone MiniLM results and model metadata with the run.
- Run state and events are committed together. In case of interrupted dispatcher execution, the next authenticated access repairs that owner's stranded state. Unknown provider measurements cannot be reconstructed after an abrupt process termination.

## Changed files

| Area | Files |
| --- | --- |
| Reproducible setup | `README.md`, `pyproject.toml`, `uv.lock`, `.env.example`, `.gitignore` |
| Database | `alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_foundation.py`, `backend/app/persistence/{admin,database}.py` |
| Service | `backend/{__init__,app/__init__}.py`, `backend/app/{config,main,schemas}.py`, `backend/app/api/{middleware,routes}.py`, `backend/app/auth/bearer.py`, `backend/app/execution/{guard,runs}.py` |
| Adapters | `backend/app/adapters/{contracts,registry,ollama,symbolic,symbolic_worker}.py` |
| Pilot and switching | `benchmarks/datasets/pilot-v1.json`, `ml/collect/pilot.py`, `benchmarks/runner/residency.py`, `artifacts/{pilot,benchmarks}/.gitkeep` |
| Tests | `backend/tests/unit/test_foundation.py`, `backend/tests/integration/test_live_foundation.py` |
| Reports | `docs/PHASE_0_REPORT.md`, `docs/PHASE_1_REPORT.md`, `docs/PROJECT_STATUS.md`, `docs/REQUIREMENTS_TRACEABILITY.md` |

## Database and API verification

The direct Supabase connection reported PostgreSQL 17.12, TLS 1.3 and pgvector 0.8.2. Alembic installed `0001_foundation` in the dedicated `neuroroute` schema. Inspection confirmed all eight application tables and the Alembic version table. The first migration attempt rolled back when SQLAlchemy interpreted colons in static JSON as bind parameters. The corrected migration ran successfully.

The runtime login authenticated separately as `neuroroute_app`. Live checks confirmed that it lacked superuser, BYPASSRLS, database and role creation, protected schema CREATE, table ownership, credential table reads, and protected table TRUNCATE. Actual protected CREATE and ALTER probes were denied. Five owner-scoped tables enforce and force row security. Each of two owners could retrieve their own records. Cross-owner reads and updates failed, and missing, malformed and expired transaction context revealed zero records.

| API check | Observed HTTP status |
| --- | --- |
| `GET /healthz` and `GET /readyz` | 200. Readiness reported actual database, model and dispatcher checks |
| `GET /api/v1/components` | 200 with valid authentication and 401 without a valid bearer |
| `POST /api/v1/runs` | 202 for an accepted run, 409 on conflicting replay, 413 for oversized payload, and 422 for invalid component input |
| `GET /api/v1/runs/{run_id}` | 200 for its owner and 404 across owners |
| `GET /api/v1/runs/{run_id}/telemetry` | 200 for its owner and 404 across owners |

## Live adapters and telemetry

Both Qwen tags returned real generation results and persisted measured attempts for every final pilot execution. MiniLM run `redacted-id` returned two finite, distinct 384-dimensional vectors with norms 1.0000002 and 0.9999999. The restricted PostgreSQL session accepted a returned vector as `vector(384)` and reported TLS 1.3. The live SymPy adapter returned `["7"]` for `3*x+5=26` and `"24"` for `4*6`. The API persisted the attempt and returned it in the authenticated telemetry response.

Two simultaneous live requests verified non-overlapping Qwen and MiniLM execution intervals. A second Windows backend process was rejected at startup by the checkout lock with a nonzero exit. Offline timeout and cancellation tests confirmed that pending provider work retains the inference gate.

## Fixed-baseline pilot

The final collection recorded 20 completed runs and 20 measured attempts. The pilot used a 2,048-token context, a 256-token output cap, temperature 0, seed 42, prompt version `concise-v1`, and configuration digest `1d2f2f2f2800fe4ef17ad291e330b4fa1694118cfea3d8e03b15159fb5a0362b`. Each model saw each task once under natural residency. Passage QA supplied the same synthetic passages to both models.

| Fixed route | Correct | Text QA | Math | Passage QA | Mean run wall s | Median run wall s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5 1.5B | 4/10 | 3/3 | 0/4 | 1/3 | 5.186 | 6.515 |
| Qwen2.5 7B | 5/10 | 3/3 | 1/4 | 1/3 | 6.908 | 6.743 |

The rubric requires numeric-only math formats and specified passage citations. Both models returned the right fraction with extra text for one task and the right museum opening time without its citation. These outcomes scored zero under the specified format. This development pilot checks execution and scoring. Adaptive performance remains a held-out evaluation question.

Example telemetry for the question whose answer was `Mars`. Times are seconds except queue time. Run wall includes submission-to-adapter-completion work, including database staging and dispatch queueing. Attempt wall begins at adapter execution and includes provider observation work. Final persistence and polling occur after the recorded run wall.

| Model | Run ID | Run wall | Attempt wall | Queue ms | Ollama total | Load | Prefill | Generation | Input/output tokens | Generation tokens/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| 1.5B | `redacted-id` | 6.186 | 4.795 | 0.082 | 4.718 | 4.552 | 0.116 | 0.046 | 63/3 | 65.89 |
| 7B | `redacted-id` | 11.875 | 10.415 | 0.077 | 10.336 | 9.858 | 0.321 | 0.146 | 63/3 | 20.48 |

The initial engineering collection required a correction to its missing-measurement annotation. Its measurements and output are retained separately in the database and in `artifacts/pilot/pilot-initial-v1.jsonl`. The final export is [pilot-v1.jsonl (source reference)](PUBLIC_RELEASE.md#omitted-material).

## Residency and switching

The [residency checkpoint (source reference)](PUBLIC_RELEASE.md#omitted-material) contains 12 unique completed runs. The collector resumed after a local HTTP timeout while retrieving telemetry and reused the original idempotency key. An observation after the interruption had no resident source model. The table retains that observation as a target load. A separate [confirmation pair (source reference)](PUBLIC_RELEASE.md#omitted-material) added a second confirmed 1.5B to 7B switch. Each confirmed switch below had the named source observed immediately before dispatch and the target observed afterward. Residency observations describe snapshots around requests.

| Condition | Run wall s | Ollama load s |
| --- | --- | --- |
| 1.5B requested unload, empty resident set | 5.558 | 3.670 |
| Warm 1.5B, two observations | 1.682, 1.516 | 0.007, 0.008 |
| 1.5B → 7B, two confirmed observations | 10.670, 10.989 | 8.794, 9.077 |
| 7B after empty resident set on resumed sequence | 10.421 | 8.443 |
| Warm 7B, two observations | 2.025, 2.050 | 0.008, 0.009 |
| 7B → 1.5B, two confirmed observations | 6.608, 6.996 | 5.039, 5.232 |
| Requested unload with the other model resident, 3 records | 10.843, 10.130, 10.752 | 8.985, 7.250, 8.816 |

Ollama acknowledged all four unload requests. Warm 1.5B and warm 7B both had sub-10 ms load observations. The switch records are individual observations. Energy, per-request GPU consumption, and monetary cost are unavailable.

## Design decisions and limits

The Phase 1 brief authorizes both MiniLM and symbolic execution now. The master guide introduces retrieval and graph composition in Phase 3. The Phase 1 registry therefore exposes the two computational adapters directly. `node_attempts` carries telemetry, and `benchmark_results` carries both the route outcome and its evaluation. This follows the approved relationships without duplicating result tables.

The API accepts opaque, high-entropy local bearer tokens backed by the dedicated owners table. Provisioning wrote ignored local credential files. Windows permissions on the generated credential files and the original `.env` were restricted to the current user, System and Administrators. A byte-for-byte check verified the existing `.env` content. Credential scanning against Git candidates reported no match.

The dispatcher coordinates the documented checkout and backend process. Independent Ollama clients and other checkouts fall outside its lock. Effective Ollama server tuning remains partly unverified. The collector times include normal PostgreSQL staging and local service overhead. An interrupted in-flight request can leave partial telemetry unavailable. Local resource consumption and monetary cost remain unmeasured.

## Final verification

| Check | Result |
| --- | --- |
| `uv lock --check` | Passed, 41 packages resolved |
| `ruff check backend ml benchmarks` | Passed |
| `ruff format --check backend ml benchmarks` | Passed, 23 files |
| `mypy backend/app ml benchmarks` | Passed, 18 source files |
| `pytest -q` with live tests disabled | 23 passed, 0 failed, 5 skipped |
| `pytest -q` with `NEUROROUTE_LIVE_TESTS=1` on final build | 28 passed, 0 failed, 0 skipped |

The final live suite exported the saved pilot twice with byte-identical outputs. The second invocation collected zero new rows and resumed all 20.

| Acceptance gate | Evidence |
| --- | --- |
| 1. Backend starts | Final FastAPI process reached application startup and listened on loopback. |
| 2. Migrations complete | Supabase recorded Alembic `0001_foundation` in the dedicated schema. |
| 3. Runtime connection works | `neuroroute_app` authenticated separately over TLS 1.3. |
| 4. Runtime restrictions verified | Permission queries and denied protected CREATE and ALTER ran against Supabase. |
| 5. Two-owner isolation | Both principals passed API and SQL checks. Missing and invalid local context failed closed. |
| 6. Health and readiness | Both endpoints returned 200 with successful dependency probes. |
| 7. Real Qwen adapters | Each returned 10 completed final pilot results. |
| 8. Real MiniLM embeddings | Live batch returned two valid 384-dimensional vectors and pgvector accepted a stored result. |
| 9. Symbolic adapter | Live equation solving and arithmetic returned expected results. |
| 10. Ollama concurrency | Live Qwen and embedding intervals were serialized and a second backend process was rejected. |
| 11. Telemetry persistence | Attempts were retrieved both through authenticated API access and from PostgreSQL. |
| 12. Fixed baselines | Both ran with the same prompt, budget and scoring protocol on every task. |
| 13. Pilot completion | 20 of 20 task-route outcomes recorded and exported. |
| 14. Resume | Replays reused all 20 saved outcomes and exported identical JSONL. |
| 15. Automated checks | All live and offline checks completed with the counts above. |
| 16. Credentials | Local credentials are ignored and the Git candidate scan passed. |

All 16 Phase 1 acceptance gates passed. No manual credential action is required. The Phase 1 checkpoint was approved on 1 December 2026. Phase 2 requires separate explicit authorization.
