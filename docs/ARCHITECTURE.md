# NeuroRoute architecture

Phase 0 proposal for SNH-AI-02. The initial domains are text QA, document QA and restricted arithmetic or algebra. Execution, telemetry and benchmark evidence are first-class product outputs.

## Phase 5B Studio additions

Authenticated Studio read paths expose cached Windows host resource measurements and observed standalone CPU NLI worker readiness. Host observations are separate from execution events. The retrieval journal persists the actual cosine similarity derived from pgvector distance, with nullable read projections for earlier records. Graph history filters using the original owner-scoped definitions and routing decisions. These paths use the existing schema and authorization boundaries. [Studio architecture](FRONTEND_ARCHITECTURE.md) · [API contracts](FRONTEND_API_INTEGRATION.md)

## Repository layout

The root will hold `pyproject.toml`, `uv.lock`, `.env.example`, `.gitignore` and `README.md`. Introduce directories only in their approved phase.

| Path | Responsibility |
| --- | --- |
| `backend/app/api/`, `schemas/`, `auth/` | FastAPI endpoints, versioned Pydantic contracts, authenticated principals |
| `backend/app/config.py`, `main.py` | Validated settings, process lifecycle and dependency wiring |
| `backend/app/profiling/`, `routing/` | Pre-route features, route catalog, prediction artifact loading, feasibility and policy |
| `backend/app/graph/`, `execution/` | Typed graph compiler, validation, scheduler, budgets and run controller |
| `backend/app/adapters/`, `retrieval/`, `verification/` | Component registry, Ollama, MiniLM, symbolic tooling, document retrieval and verification |
| `backend/app/persistence/`, `telemetry/` | Transactional repositories, tenant context, traces and usage |
| `backend/alembic/` | Schema migrations and application grants |
| `backend/tests/` | Unit, integration and opt-in live smoke tests |
| `ml/prepare/`, `collect/`, `train/`, `evaluate/`, `artifacts/` | Split creation, outcome collection, offline model lifecycle and versioned manifests |
| `benchmarks/datasets/`, `runner/`, `reports/` | Frozen manifests and rubrics, paired runs and evaluation reports |
| `artifacts/` | Hardware CSV and approved reproducibility evidence. Ignore private and regenerable outputs by default |
| `frontend/`, `frontend/e2e/` | Next.js workspace and Playwright tests |
| `docs/`, `infra/`, `.github/workflows/` | Architecture, operational runbooks, deployment configuration and CI |

## Control flow and component contracts

1. Authenticate the caller, validate the request and create a run. A pre-execution profiler derives input, task and document-scope features. The scheduler captures queue depth and available residency signals.
2. Enumerate eligible compositions of registered components. Predict correctness, latency and token/resource usage for each candidate. Apply hard limits and a validation-selected correctness floor where calibration supports it. Rank feasible nondominated routes by configured latency and token weights, with stable tie-breaking. With unavailable predictions, use a disclosed heuristic or abstain if no route fits. Record the candidate set and decision factors.
3. Compile the selected route into a typed directed acyclic graph with explicit port mappings. Validate acyclicity, registered component versions, input and output types, required dependencies, owner scope and budgets. Persist each graph version before execution.
4. Schedule ready nodes with `asyncio`. A single shared Ollama permit covers generation and embeddings, including offline profiling when it shares the service. A bounded CPU pool handles independent work. Use an isolated, terminable worker for potentially expensive symbolic operations. Start with one backend scheduler process for the local Ollama instance. When scaling, retain a single dispatcher or coordinate the permit across processes.
5. Verify outputs, decide whether to stop, and compile a new revision when a typed reason permits another route. Keep completed, still-valid outputs addressable by revision and node ID. Finish with a persisted answer, qualified outcome or explicit abstention, plus citations and measurable usage.

| Contract | Fields and responsibility |
| --- | --- |
| `RunRequestV1` / `RunBudgetV1` | Input, scoped document references, quality mode, deadline, token budget and server-capped node/attempt/revision limits |
| `RequestFeaturesV1` / `ResourceSnapshotV1` | Pre-route request features, feature-schema version, candidate model residency (known/unknown), queue state and hardware profile |
| `RouteEstimateV1` / `RouteDecisionV1` | Route version, eligibility, score or calibrated probability with provenance, predicted latency quantiles and resource estimates, chosen route and reason codes |
| `GraphSpecV1` / `NodeSpecV1` | Run and revision IDs, parent revision, component/version, dependency IDs, typed input references and budget caps |
| `Component` / `NodeResultV1` | A registry entry with version, input/output type and resource class. `execute(input, context)` yields typed output, status, verification signals where relevant, measured usage and sanitized error code |
| `VerificationResultV1` | Pass, fail or inconclusive, signal availability, evidence references, verifier version and reason code |
| `RunEventV1` / `RunResultV1` | Ordered event cursor and typed payload. Final state includes answer, citations, selected graph revision, confidence provenance and reported usage |

Example initial graphs are `generate_fast`, `retrieve → generate_with_evidence → verify_evidence`, and `parse → solve_symbolically → explain → verify_math`. Evidence failure can append query rewrite, retrieval and stronger generation. Mathematical failure can trigger exact solving or regeneration from the exact result. Weak general QA can escalate to the strong model within budget. Missing evidence or exhausted budget can cause abstention. Record concise codes such as `LOW_EVIDENCE` and `BUDGET_EXHAUSTED`.

Use an end-to-end monotonic deadline that includes queue time. Reserve bounded prompt/output capacity and attempts before dispatch, then reconcile observed usage. Use conservative token bounds when tokenization is unavailable. Debit reservations conservatively for unknown usage. Cancel queued work at deadline. A client timeout may leave provider work in flight, so gate subsequent dispatch until provider capacity is safe. Initial local generation settings are 2,048 context tokens, up to 256 output tokens, temperature 0 and seed 42 for benchmarks. Proposed ceilings are two revisions and 12 total node attempts including retries per run, with at most one transient retry per node when eligible. Track queue, wall, load, prefill and generation durations separately. Wall time across parallel nodes is measured at run boundaries. Keep unknown token, VRAM, energy and monetary values nullable and report availability. [Ollama generation telemetry](https://docs.ollama.com/api/generate) · [Ollama residency API](https://docs.ollama.com/api/ps)

## API boundaries

| Endpoint | Contract |
| --- | --- |
| `GET /healthz`, `GET /readyz` | Liveness and readiness with bounded dependency probes and sanitized status |
| `POST /v1/runs` | Validate ownership and limits, accept an owner-scoped idempotency key, return `202` with run ID and status. A reused key with different arguments returns a conflict |
| `GET /v1/runs/{id}` | Owner-scoped snapshot. States are `queued`, `running`, `completed`, `abstained`, `failed` and `cancelled`. Completed qualified answers carry an explicit verification status |
| `GET /v1/runs/{id}/events` | Owner-scoped SSE, replay after `Last-Event-ID` and follow live events. For an expired cursor, fetch a snapshot and restart from its watermark. Persist state transitions and their events in the same transaction |
| `POST /v1/runs/{id}/cancel` | Owner-scoped, idempotent cancellation. Cancel queued work and prevent further scheduling |
| `POST /v1/documents` | Owner-scoped ingestion of bounded authorized text/PDF, chunks and citation offsets |
| `POST /v1/feedback`, `GET /v1/benchmarks/{id}` | Explicit owner-scoped run feedback, and read access to approved published benchmark summaries |

Expose route confidence as an estimate of candidate success with route-stage information. Expose answer confidence as a nullable calibration output using post-execution signals, with verifier status independent of the probability field. Include stable public errors and sanitized events. Keep raw provider payloads, secrets and private reasoning out of events. The frontend consumes these APIs. Offline ML and benchmark tools use versioned manifests and adapters without serving traffic.

## Storage and roles

Use a dedicated application schema within the NeuroRoute Supabase project. Normalize identity and relationships, keeping versioned graph, estimate and usage details in JSONB where useful. Use indexed parent FKs, composite owner FKs on private child records, and uniqueness for `(run_id, revision)`, `(run_id, event_sequence)`, owner/idempotency key, and graph/node/attempt number. Allocate event sequences transactionally and make node attempt transitions replay-safe. Use UTC timestamps for persistence.

| Relation | Principal data |
| --- | --- |
| `runs`, `run_events` | Owner, request fingerprint, budget, lifecycle timestamps, final status/result and cursor-addressable events |
| `graph_versions`, `node_attempts`, `route_decisions` | Immutable revision graph, parent revision, node attempt status and telemetry, policy version and reason codes |
| `documents`, `document_chunks` | Owner, ingest state, text digest, source offsets, content and `vector(384)` with embedding model version. Begin with owner-scoped exact similarity search and index after measuring scale |
| `feedback` | Run and owner, feedback label, provenance and timestamp. Treat user feedback as a separate label source pending review |
| `benchmark_runs`, `benchmark_results` | Dataset/config/model digests, execution regime, route outcome, rubric version, measured usage and publication state |

Provision with `MIGRATION_DATABASE_URL` in the migration runner only. Where hosted privileges permit, use a no-login application-schema owner and a dedicated migration login with controlled ownership privileges. Verify the current migration identity and platform grants first. Use `DATABASE_URL` for a distinct runtime login with only required schema usage and per-table operations, no ownership, schema creation, role administration, superuser or `BYPASSRLS`. Keep application tables outside public Data API exposure unless explicitly needed. Use deployment secret storage to distribute credentials.

Verify identity at the API boundary using a trusted issuer and subject, and map it to an internal owner ID. For each request or job transaction, set the bound owner using transaction-local database context on the same connection before accessing owner-scoped tables. Apply RLS `USING` and `WITH CHECK` rules. Deny missing context and prevent transaction context leakage across pooled connections. The runtime connection is a trusted API credential. Bind parameters and test both API authorization and database isolation across two owners. Worker paths carry the verified owner with the job. Separate internal benchmark writes from public summary access. [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)

Use Psycopg 3 with Alembic and a compatible migration dialect. Phase 0 verification uses the supplied direct DSN in memory with a bounded, read-only PostgreSQL session, checking authentication, session TLS, `pg_extension` for `vector` and optional extension version. If direct networking is unavailable, verify the project's supported IPv4 connection option before changing configuration. `sslmode=require` requires encryption. Prefer `verify-full` with trusted certificate configuration for deployment after verification. [Supabase connection options](https://supabase.com/docs/guides/database/connecting-to-postgres) · [PostgreSQL TLS modes](https://www.postgresql.org/docs/current/libpq-ssl.html)

## Phase 2D single-component dispatch

The authenticated runs API accepts either a registered component request or a typed routed request. The standalone service observes local Ollama state and reuses the Phase 2C lexical predictors, eligibility rules and Pareto optimizer. The capability policy leads. Explicit learned execution is allow-listed and shadow scoring shares the observation without creating a second execution. Routing history lives on the owner-protected run row. The dispatcher can record one revalidation and select a replacement before execution. [Integration and timing](ROUTING_INTEGRATION.md) · [Champion and challenger](CHAMPION_CHALLENGER.md)

Phase 3 uses a closed, task-conditioned compiler, asynchronous dependency scheduling and a transactional ordered graph journal. See [DAG engine](DAG_ENGINE.md) and [Phase 3 report](PHASE_3_REPORT.md) for the implemented boundaries and live verification.

## Phase 4 implementation preview

The graph API offers opt-in verification and a bounded arithmetic correction path. Verification findings and revisions use the existing owner-scoped graph journal. See [verification architecture](VERIFICATION_ARCHITECTURE.md), [post-execution reliability](POST_EXECUTION_CONFIDENCE.md) and [escalation policy](ESCALATION_POLICY.md).
