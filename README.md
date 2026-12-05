# NeuroRoute

**Adaptive inference orchestration for SpectoV National Hackathon 2026 · AI Track SNH-AI-02.** NeuroRoute compiles tasks into typed computational graphs and chooses among locally running language, retrieval and symbolic components. It records why a route was chosen, how it executed, and whether an eligible correction improved the answer.

![NeuroRoute public landing](docs/images/phase5b/landing.png)

## Problem and approach

A fixed inference pipeline spends the same class of compute on tasks with different needs. NeuroRoute routes under explicit budgets. It can select symbolic computation for eligible arithmetic, embed and retrieve private evidence for a grounded query, or call a registered language model. The compiler turns the selected route into a typed DAG. The scheduler tracks deadlines, attempts and resource use, while the executor journals decisions and outcomes for replay.

## How it works

- **Adaptive routing.** Capability rules are the default. An authorized learned mode uses versioned supervised correctness and latency estimators trained on grouped development outcomes, with validation kept separate from held-out evaluation.
- **Typed graph execution.** FastAPI compiles bounded DAGs and runs Qwen 1.5B, Qwen 7B, MiniLM and SymPy through declared adapters. Studio replays the durable journal over SSE, including retained nodes and graph revisions.
- **Verification and escalation.** Exact arithmetic checks, evidence provenance, constrained structure and CPU DeBERTa relation signals inform a conservative policy. A bounded escalation can use symbolic correction, a larger model or additional retrieval. Numerical reliability is unset and semantic acceptance is disabled.
- **Private workspaces.** Owner-scoped PostgreSQL and pgvector records support history, evidence retrieval and journals. Studio keeps owner credentials behind the server-side session boundary.

```mermaid
flowchart LR
  S[Next.js Studio] -->|owner-authenticated calls and SSE| A[FastAPI]
  A --> G[Typed DAG, routing and verification]
  G --> O[Serialized Ollama · Qwen and MiniLM]
  G --> W[Isolated SymPy and CPU NLI]
  A --> P[(PostgreSQL and pgvector)]
  G --> P
```

## Routing methodology

The learned pipeline extracts pre-dispatch features from typed requests and observable provider state. Grouped development outcomes train route-correctness and latency estimators. Validation compares raw and calibrated scores, and the held-out benchmark stays separate from fitting. The optimizer filters infeasible routes, compares the Pareto frontier for predicted correctness, latency and compute, and ranks routes by correctness minus normalized latency and compute penalties. Route success estimates and post-execution answer verification are separate signals. [Features](docs/FEATURE_ENGINEERING.md) · [Decision framework](docs/ROUTING_POLICY.md) · [Calibration](docs/CONFIDENCE_CALIBRATION.md)

## What the benchmark found

The sealed primary evaluation used 30 submissions per policy. Development outcomes trained the route estimators. The frozen evaluation reported paired effects and retained the original ablation incident separately from its 85-submission recovery.

| Primary policy | Correct | Mean latency |
| --- | ---: | ---: |
| Fixed Qwen 1.5B | 11/30 | 4.70 s |
| Fixed Qwen 7B | 18/30 | 12.88 s |
| Capability routing | 19/30 | 11.18 s |
| Capability with verification and escalation | 5/30 | 13.31 s |
| Learned with verification and escalation | 5/30 | 13.06 s |

Capability routing observed a 3.3 percentage-point improvement, a 13.2% lower mean latency and 100% fewer 7B calls against fixed Qwen 7B. Statistical superiority was not established. Each verified policy accepted five correct answers and abstained on 25 tasks. The original joint hypothesis was unmet and **R6 remains open**. Independent replication and better verification coverage are future work. [Benchmark report](docs/PHASE_5A_REPORT.md) · [Submission summary](docs/HACKATHON_SUBMISSION_GUIDE.md)

## Repository and deployment

| Path | Contents |
| --- | --- |
| `backend/` | FastAPI, typed graphs, authentication, persistence and tests |
| `frontend/` | Next.js Studio, UI tests and browser tests |
| `ml/`, `benchmarks/` | Development training, routing analysis and sealed evaluation tools |
| `artifacts/` | Approved model artifacts and retained research evidence |
| `docs/`, `scripts/` | Architecture, operations, release checks and demo materials |

Use the Windows-native deployment for the live demo. It needs Python 3.12, uv, Node 24, the approved Ollama model digests, local NLI assets and an authorized PostgreSQL/pgvector runtime role. The deployment guide covers sanitized environment templates, pinned model provisioning, exact PowerShell commands, the private Compose definitions and hosted design. Hosted inference and container runtime are pending validation. A public clone cannot reproduce protected experiments without authorized inputs.

[Deployment and configuration](docs/DEPLOYMENT_GUIDE.md) · [Seven architecture diagrams](docs/PRODUCTION_ARCHITECTURE.md) · [Testing](docs/FRONTEND_TESTING.md) · [Demo walkthrough](docs/DEMO_GUIDE.md) · [Release status](docs/PHASE_6_REPORT.md)

![Mobile Resource Analytics in the Studio with synthetic test readings](docs/images/phase5b/resources-mobile-fixture.png)


## Setup and demonstration

See the [public quickstart](docs/PUBLIC_QUICKSTART.md) for locked dependency setup, database migrations, local model provisioning and the first Studio run. The engine uses Python, FastAPI, Pydantic, PostgreSQL with pgvector, Ollama, SymPy and scikit-learn. Studio uses Next.js, React and TypeScript. [Demo walkthrough](docs/DEMO_GUIDE.md) · [API contracts](docs/GRAPH_API_CONTRACT.md) · [Operations](docs/OPERATIONS_RUNBOOK.md)

## Reproducibility and roadmap

The export includes the frozen prompt splits, benchmark protocol, scoring and training source, model checksums, retained aggregates and selected sanitized task-level outcomes. The original benchmark ran on one laptop and six held-out task families. Use fresh independent families for future evaluation. The original raw journals and protected scorer inputs are needed for exact historical replay. Windows-native demo validation is recorded. Docker image builds and runtime verification, strict production TLS, hosted CI and public deployment remain pending. Future research includes independent replication and expanded verifier coverage. [Research snapshot](docs/PUBLIC_RELEASE.md) · [Inclusion manifest](PUBLIC_RELEASE_MANIFEST.json)

## License

Original NeuroRoute code is licensed under [Apache License 2.0](LICENSE). Dependencies and upstream models retain their own terms. [Third-party licensing](docs/THIRD_PARTY_LICENSES.md)
