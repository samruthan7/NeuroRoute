# NeuroRoute submission packet

- **Project:** NeuroRoute
- **Event:** SpectoV National Hackathon 2026, AI Track SNH-AI-02
- **Public deployment:** https://neuro-route-orpin.vercel.app
- **Recorded evaluation:** https://neuro-route-orpin.vercel.app/evaluation
- **Credential-free Recorded Studio:** https://neuro-route-orpin.vercel.app/replay
- **Technical evaluation:** https://neuro-route-orpin.vercel.app/requirements

## Submission text

Judges can open Recorded Studio without a workspace token, replay five genuine development journals, inspect node outputs and graph revisions, compare routing candidates under budget constraints, and download structured reports. The public demo works without live inference. The separate private Studio uses workspace-token authentication for live execution.

NeuroRoute is an adaptive inference orchestration engine that compiles requests into bounded computational graphs. It selects from two Qwen 2.5 models, SymPy and MiniLM retrieval. A conservative verification layer uses exact computation, structural checks, evidence provenance and CPU DeBERTa NLI signals. Studio exposes route decisions, measured execution costs, verification findings and bounded revisions. PostgreSQL persists the owner-scoped event journal, which Studio can resume over SSE.

The project combines capability-based routing and a trained route-correctness estimator with inspectable execution. When the checks and remaining budget permit, the engine can revise a graph through exact symbolic correction, a larger language model or another retrieval attempt. Each revision retains eligible completed work and preserves the original budget. Predicted route correctness applies to candidates. Calibrated answer confidence is unavailable.

**Architecture and stack.** Next.js, React and TypeScript present the Studio and proxy authenticated requests to FastAPI. Pydantic validates the typed request. The routing policy filters candidates by capability and budget, then the compiler builds a typed DAG. A serialized Ollama dispatcher serves Qwen 2.5 1.5B, Qwen 2.5 7B and MiniLM. Isolated workers handle SymPy and CPU DeBERTa. PostgreSQL with pgvector stores owner-scoped data; ordered journal events stream back over SSE. The offline Python and scikit-learn pipeline trains correctness and latency estimators separately from the frozen held-out evaluation.

## Benchmark evidence

| Frozen primary policy | Correct | Mean latency | 7B dispatches |
| --- | ---: | ---: | ---: |
| Fixed Qwen 1.5B | 11/30 | 4.70 s | 0 |
| Fixed Qwen 7B | 18/30 | 12.88 s | 30 |
| Capability routing | 19/30 | 11.18 s | 0 |
| Capability with verification and escalation | 5/30 | 13.31 s | 0 |
| Learned with verification and escalation | 5/30 | 13.06 s | 2 |

On 30 paired tasks across six families, capability versus fixed 7B observed +3.3 percentage points accuracy (95% family-bootstrap interval −33.3 to +46.7), +13.2% mean latency reduction (−14.7% to +39.8%) and 100% fewer 7B dispatches (100% to 100%). The primary verified-capability contrast observed −43.3 points (−90.0 to +16.7) and −3.3% latency reduction (−85.5% to +42.8%). Each verified arm abstained 25 times and accepted five correct answers. Statistical superiority was not established and **R6 performance acceptance remains open**. The original ablation incident and the separate 85-submission recovery remain in the frozen report. [Primary results and all intervals](PHASE_5A_REPORT.md) · [Recovery protocol](PHASE_5A_ABLATION_RECOVERY_PROTOCOL.md)

## Submission checklist

- [x] Production Launch Studio opens Recorded Studio without login. Anonymous visitors can inspect genuine traces, the technical evaluation and the interactive policy comparison.
- [x] Hosted browser checks covered replay, revisions, node inspection, budget controls, report downloads, mobile layout and private API denial.
- [ ] Review the submission portal fields and record the public walkthrough using the [demo script](DEMO_GUIDE.md).

Private hosted live inference is a separate operator-controlled path. It is outside the public recorded demo and is not needed for judging the recorded evidence.
