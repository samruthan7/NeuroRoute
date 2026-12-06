# NeuroRoute

**Adaptive Computational Intelligence Assistant (SNH-AI-02).** NeuroRoute is a live, chat-first multimodal AI assistant powered by adaptive computational orchestration, trained Phase 2B/2C ML routing estimators, dynamic typed execution graphs, deterministic CPU tools, document retrieval, verification, and bounded automatic escalation.

## Product Architecture

- **Chat-First Assistant (`/`)**: Opens directly into the conversational workspace with zero login friction using automatically provisioned, PostgreSQL RLS-isolated guest sessions. Supports streaming SSE responses, conversation memory (create, rename, delete, edit & resubmit, regenerate, stop generation), Markdown + KaTeX equations + syntax-highlighted code blocks, document uploads (TXT, MD, CSV, PDF, DOCX), image attachments, voice/audio input, and an expandable real-time **Execution Inspector**.
- **Provider-Neutral Inference (`backend/app/providers/`)**: Primary public cloud profile uses **Cloudflare Workers AI** (`@cf/meta/llama-3.1-8b-instruct-fast`, `@cf/qwen/qwen3-30b-a3b-fp8`, `@cf/meta/llama-3.2-11b-vision-instruct`, `@cf/openai/whisper`, `@cf/baai/bge-small-en-v1.5` in versioned embedding spaces), with optional adapters for Google Gemini, Groq, OpenRouter, or any HTTPS OpenAI-compatible endpoint alongside the preserved local Windows Ollama profile (`qwen2.5:1.5b`, `qwen2.5:7b`, `all-minilm:l6-v2`). Tracks provider health, daily Neuron quotas, bounded concurrency, and circuit breakers.
- **Trained ML Routing & Capability Policies (`backend/app/agent/router.py`, `backend/app/routing/`)**: Evaluates `phase2b-features-v1` structural/lexical features with checksum-verified `correctness.joblib` and `latency.joblib` artifacts (`phase2b-models-v1` / `phase2c-v1`), keeping Qwen-trained correctness predictions honestly scoped as reference signals while applying validated capability routing across cloud and local models.
- **Typed Tool Registry (`backend/app/tools/`)**: Isolated SymPy symbolic worker (`arithmetic`, `simplify`, `solve`, `differentiate`, `integrate`), safe arithmetic calculator, unit converter, date/time calculator, structured CSV/JSON analyzer, bounded document extractor, pgvector cosine retrieval, and optional authorized search.
- **Verification, Escalation & Termination (`backend/app/agent/verifier.py`, `orchestrator.py`)**: Exact math equivalence, structured JSON schema validation, citation provenance, and CPU DeBERTa NLI (`cross-encoder/nli-deberta-v3-xsmall`) inform bounded automatic escalation (`symbolic_correction`, `larger_model`, `additional_retrieval`, `provider_fallback`) and explicit termination reasons. Calibrated answer confidence remains explicitly marked `Unavailable`.
- **Observability & Evaluation**: Owner-scoped `/history` with search/filters/JSON+Markdown report export, `/analytics` separating live session telemetry from frozen benchmarks, `/evaluation` & `/requirements` covering R1–R6, and `/archive` (formerly Recorded Studio) preserving historical Phase 4 traces.

```mermaid
flowchart LR
  User[Next.js Chat Assistant & Inspector] -->|Guest Cookie / Owner Bearer + SSE| API[FastAPI Orchestration Engine]
  API --> Agent[NeuroRouteAgent: Analyze · Estimate · Budget · Compile]
  Agent --> ML[Trained Phase 2B/2C Estimators & Capability Router]
  Agent --> Tools[Tier 0 Tools: SymPy · Calc · Units · Data · Extract]
  Agent --> Cloud[Cloudflare Workers AI / Optional Cloud / Local Ollama]
  Agent --> Verify[Verifier: Exact · JSON · Citations · CPU DeBERTa NLI]
  API --> DB[(Supabase PostgreSQL + pgvector + Forced RLS)]
```

## Preserved Phase 5A Held-Out Benchmark

The original sealed Phase 5A evaluation (30 held-out tasks per policy, 150 primary outcomes) is preserved unchanged:

| Primary policy | Correct | Mean latency |
| --- | ---: | ---: |
| Fixed Qwen 1.5B | 11/30 (36.7%) | 4.70 s |
| Fixed Qwen 7B | 18/30 (60.0%) | 12.88 s |
| Capability routing | 19/30 (63.3%) | 11.18 s |
| Capability with verification and escalation | 5/30 (16.7%) | 13.31 s |
| Learned with verification and escalation | 5/30 (16.7%) | 13.06 s |

Capability routing observed a 3.3 percentage-point accuracy difference, 13.2% lower mean latency, and 100% fewer 7B calls relative to fixed Qwen 7B; statistical superiority was not established and **R6 remains open**. A separately versioned production evaluation protocol is in `benchmarks/datasets/neuroroute-prod-v1/` and `benchmarks/runner/prod_eval.py`.

## Repository Layout

| Path | Contents |
| --- | --- |
| `backend/app/agent/` | `NeuroRouteAgent` input analyzer, complexity estimator, ML router, verifier, orchestrator |
| `backend/app/providers/` | Provider-neutral adapters (`CloudflareWorkersAIProvider`, `GeminiProvider`, `OpenAICompatibleProvider`, `OllamaProvider`) & circuit breakers |
| `backend/app/tools/` | Typed tool registry & bounded document extractor (`TXT`, `MD`, `CSV`, `PDF`, `DOCX`) |
| `backend/app/api/`, `persistence/`, `auth/` | Guest session provisioning, conversations/executions/documents APIs, Alembic `0001`–`0005`, forced RLS |
| `frontend/` | Chat-first Next.js workspace, `@xyflow/react` DAG inspector, `/history`, `/analytics`, `/evaluation`, `/archive` |
| `ml/`, `benchmarks/`, `artifacts/` | Phase 2B/2C estimators, frozen Phase 5A results, and `neuroroute-prod-v1` evaluation |

## Local Development & Verification

```powershell
# Backend
uv sync --locked --python 3.12 --extra nli
uv run --locked ruff check backend scripts
uv run --locked ruff format --check backend scripts
uv run --locked python scripts/release_integrity.py
uv run --locked python scripts/release_scan.py
uv run --locked python -m pytest backend/tests/unit -q
uv run --locked python -m backend.app.main

# Frontend
Set-Location frontend
npm.cmd ci
npm.cmd run lint
npm.cmd run typecheck
npm.cmd test
npx.cmd next build --webpack
npm.cmd run e2e
```

## Cloud Configuration

Set runtime environment variables on the persistent backend host (see `.env.production.example` and `docs/DEPLOYMENT_GUIDE.md`):
- `NEUROROUTE_MODE=production`
- `DATABASE_URL` (restricted `neuroroute_app` role with `sslmode=verify-full`) and `PGSSLROOTCERT`
- At least one hosted inference key (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, or `OPENAI_COMPAT_BASE_URL` + `OPENAI_COMPAT_API_KEY`)
- `GUEST_PROVISION_SECRET` shared securely with the Vercel Next.js server (`STUDIO_SESSION_KEY` + `NEUROROUTE_API_ORIGIN`).

## License

Original NeuroRoute project code is licensed under [Apache License 2.0](LICENSE). See [third-party licensing](docs/THIRD_PARTY_LICENSES.md).
