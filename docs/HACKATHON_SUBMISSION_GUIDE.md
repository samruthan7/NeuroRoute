# Hackathon Submission Guide

## Submission Description (SNH-AI-02)

**NeuroRoute** is a production-oriented, adaptive computational AI assistant that transforms every user question into an inspectable, dynamically routed execution graph. Rather than sending every prompt to a single fixed LLM, NeuroRoute analyzes task structure and modalities, scores candidate routes using checksum-verified Phase 2B/2C ML estimators alongside live capability policies, dispatches deterministic CPU tools (SymPy symbolic algebra, exact calculator, unit conversion, structured CSV/JSON profiling, bounded document extraction) in parallel with pgvector document retrieval, streams responses from provider-neutral hosted or local models, runs post-generation verification (exact symbolic residual checks, JSON schema validation, citation provenance, CPU DeBERTa NLI), and triggers bounded automatic escalation or provider fallback when checks fail.

## Six-Requirement Matrix

| Req | Implementation | Live Behavior | Preserved Evidence & Limitations |
| --- | --- | --- | --- |
| **R1 · Multiple components** | `backend/app/providers/`, `tools/`, `adapters/` | Tier 0 SymPy/tools, Tier 1/2 hosted or Ollama LLMs, Vision, Audio, Embeddings, CPU NLI | Phase 1–4 real executions + live assistant SSE |
| **R2 · Dynamic routing** | `backend/app/agent/analyzer.py`, `router.py`, `routing/` | Selects tier/model/tools by complexity, mode (`Fast`/`Adaptive`/`Thorough`), health, and ML scores | Phase 2B/2C estimators run live; cloud predictions honestly marked non-transferable |
| **R3 · Confidence & verification** | `backend/app/agent/verifier.py`, `execution/verification.py` | Exact math equivalence, JSON validation, citation grounding, CPU NLI, abstention | `calibrated_answer_confidence` remains `null` (`Unavailable`); no fabricated percentages |
| **R4 · Cost & latency tracking** | `backend/app/agent/orchestrator.py`, `telemetry` | Tracks wall time, TTFT, generation time, input/output tokens, strong calls | Remote APIs omit model load duration (`Unavailable`); cost stays `null` unless configured |
| **R5 · Automatic escalation** | `backend/app/agent/orchestrator.py`, `api/graphs.py` | Symbolic correction, larger-model retry, additional retrieval, provider circuit fallback | Bounded by `BudgetAllocation`; visible in Graph revisions & Escalation Timeline |
| **R6 · Measurable improvement** | `benchmarks/datasets/`, `benchmarks/runner/prod_eval.py` | Preserves frozen Phase 5A (150 primary outcomes) + `neuroroute-prod-v1` runner | **R6 remains open**: Phase 5A capability scored 19/30 (11.18s) vs 7B 18/30 (12.88s), bounds inconclusive |

## Video Walkthrough Script (2–3 Minutes)

1. **0:00–0:25 — Direct Chat-First Assistant**: Open `https://neuro-route-orpin.vercel.app`. Show that the homepage immediately opens the NeuroRoute AI Assistant with an isolated guest session (no workspace token needed) and live service readiness status.
2. **0:25–0:55 — Adaptive Math & Symbolic Verification**: Ask *"Solve x^2 - 7x + 12 = 0 and verify the roots."* Open the **Execution Inspector** to show `input.analyzed`, `routing.evaluated` (with Phase 2B estimator participation and candidate comparison), the `@xyflow/react` DAG showing SymPy + LLM + Verification, and `exact_verified` status.
3. **0:55–1:25 — Parallel Tools & Document Retrieval**: Upload a short document, ask a grounded question alongside a unit/calculation query, and inspect the parallel graph branches, cited excerpts with similarity scores, and Markdown/KaTeX rendering.
4. **1:25–1:55 — Operating Modes & Preview Playground**: Toggle **Preview Route** to inspect compiled graph & candidate costs before running inference; switch between `Fast`, `Adaptive`, and `Thorough` modes.
5. **1:55–2:30 — Observability, Archive & Honest Evaluation**: Open `/history` (search/filters + Markdown/JSON report export), `/analytics` (session telemetry vs provider health), and `/evaluation` (showing all 5 frozen Phase 5A policies and honestly noting R6 remains open).
