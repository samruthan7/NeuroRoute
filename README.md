# NeuroRoute

**Public demo build.** Launch Studio to open the recorded workspace without a token. It plays five genuine Phase 4 development journals with graph revisions, candidate estimates, budget screening, measured attempts and downloadable JSON reports. The frozen five-policy evaluation is available separately. Private workspaces retain owner-token authentication for live execution. The recorded workspace has no public inference or document writes.

Open the [public Recorded Studio](https://neuro-route-orpin.vercel.app/replay), [technical evaluation](https://neuro-route-orpin.vercel.app/requirements), or [five-policy comparison arena](https://neuro-route-orpin.vercel.app/evaluation). See the [demo walkthrough](docs/DEMO_GUIDE.md) and [hosting boundary](docs/PRODUCTION_ARCHITECTURE.md#public-recorded-studio).

**Adaptive inference with visible decisions.** NeuroRoute compiles tasks into typed computational graphs and chooses among locally running language, retrieval and symbolic components. It records why a route was chosen, how it executed, and whether an eligible correction improved the answer.

NeuroRoute is an adaptive inference orchestration engine for SpectoV National Hackathon 2026, AI Track SNH-AI-02. It compiles requests into typed graphs, selects feasible components under a resource budget and exposes routing, execution, verification and revision decisions.

The public recorded experience runs without the inference backend. Hosted live inference remains outside this release. [Public frontend](https://neuro-route-orpin.vercel.app) · [Recorded Evaluation](https://neuro-route-orpin.vercel.app/evaluation)

![NeuroRoute redesigned landing page](docs/images/landing-redesign.png)

## Architecture

```mermaid
flowchart LR
  S[Next.js Studio] --> A[FastAPI]
  A --> R[Capability and learned routing]
  R --> G[Typed DAG and bounded dispatcher]
  G --> O[Ollama with Qwen and MiniLM]
  G --> W[SymPy and CPU DeBERTa workers]
  G --> P[(PostgreSQL and pgvector)]
  P -->|Owner-scoped SSE journal| S
```

The policy filters candidates by capability, budget and observed provider state. Authorized learned mode ranks feasible routes using trained correctness and latency estimates. The executor serializes Ollama calls and journals node outcomes. Verification can accept a supported exact result, request a bounded revision or abstain. Model estimates, actual measurements and unavailable fields are displayed separately. [Architecture](docs/PRODUCTION_ARCHITECTURE.md) · [Routing](docs/ROUTING_POLICY.md)

## Compulsory requirements

| Requirement | Studio and evidence |
| --- | --- |
| R1 | Qwen 2.5 1.5B and 7B direct runs, SymPy exact calculations, MiniLM evidence retrieval and CPU DeBERTa NLI. |
| R2 | Compare exact and evidence routes in Routing Intelligence. Review versioned trained correctness and latency estimators in the Phase 2B report. Learned execution requires owner authorization. |
| R3 | Read predicted route correctness, exact and inconclusive verification, and abstention. Calibrated answer confidence is unavailable. |
| R4 | Inspect measured latency, model load, generation, verification and tokens in Resource Analytics and 7B dispatch counts in Recorded Evaluation. |
| R5 | Follow symbolic correction, a larger-model retry and a retrieval retry in Escalation Timeline or the recorded development revisions. |
| R6 | Review five frozen held-out policies, paired intervals and the separate recovery wave. Performance acceptance remains open. |

[Exact demo inputs and four-minute walkthrough](docs/DEMO_GUIDE.md) · [Traceability](docs/REQUIREMENTS_TRACEABILITY.md) · [Training report](docs/PHASE_2B_REPORT.md)

## Frozen evaluation

| Primary policy | Correct | Mean latency | 7B calls |
| --- | ---: | ---: | ---: |
| Fixed Qwen 1.5B | 11/30 | 4.70 s | 0 |
| Fixed Qwen 7B | 18/30 | 12.88 s | 30 |
| Capability routing | 19/30 | 11.18 s | 0 |
| Capability + verification and escalation | 5/30 | 13.31 s | 0 |
| Learned + verification and escalation | 5/30 | 13.06 s | 2 |

Capability routing observed +3.3 percentage points in accuracy (95% family-bootstrap interval −33.3 to +46.7) and 13.2% lower mean latency (−14.7% to +39.8%) against fixed 7B, using zero 7B calls. The verified policies each accepted five correct answers and abstained on 25. The experiment used six held-out task families and one machine. Statistical superiority was not established. The original joint target was unmet and **R6 performance acceptance remains open**. [Full report with intervals and the separate recovery](docs/PHASE_5A_REPORT.md)

![Redesigned Recorded Evaluation with frozen outcomes and paired intervals](docs/images/evaluation-redesign.png)

## Local setup

Install Python 3.12, uv, Node 24, npm and Ollama. Provision an authorized PostgreSQL database with pgvector and install the pinned Ollama and CPU NLI assets. Use the public quickstart to configure the separate database roles and workspace identity, then install locked dependencies, build Studio and start FastAPI and Studio in separate PowerShell terminals. Studio listens at http://localhost:3000. [Copy-ready quickstart](docs/PUBLIC_QUICKSTART.md) · [Deployment](docs/DEPLOYMENT_GUIDE.md)

The stack uses FastAPI, Pydantic, PostgreSQL with pgvector, Ollama, SymPy, scikit-learn, Next.js, React and TypeScript. The public export retains approved artifacts and sanitized research evidence. Full historical replay requires protected inputs. [Publication scope](docs/PUBLIC_RELEASE.md) · [Inclusion manifest](PUBLIC_RELEASE_MANIFEST.json) · [Third-party licenses](docs/THIRD_PARTY_LICENSES.md)

Original NeuroRoute code is licensed under [Apache License 2.0](LICENSE).
