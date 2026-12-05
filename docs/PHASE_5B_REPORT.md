# Phase 5B · Computational Intelligence Studio

Phase 5B adds a locally runnable, authenticated Studio over the existing FastAPI, PostgreSQL and Ollama stack. It supports task compilation and execution, durable graph replay, structured routing and verification inspection, evidence management, benchmark analysis and graph history. The reviewed Phase 5A policy, model and benchmark inputs remain intact. Phase 6 remains gated.

## Final credential-backed acceptance

The final validation ran from `C:/dev/NeuroRoute` at HEAD `d9ee51922b3289d99e9de4614e20ed566231b311` with approved access to the existing runtime configuration, owner credentials and model files. This pass resolves the access-related blockers from the earlier review. It changed documentation only.

| Check | Observed result |
| --- | --- |
| Authenticated host telemetry | Both owners received HTTP 200. At 13:49:01 UTC on 2026-12-05 the host returned 21.48% CPU, 69% RAM, 5,007,912,960 available bytes, 0% GPU, 0 of 6,144 MiB VRAM and 53 °C. The endpoint exposes shared host observations and carries no owner data. |
| Authenticated CPU NLI readiness | Both owners received HTTP 200. The live endpoint reported registered, available and initialized with a recorded worker timestamp. Numerical reliability was null and semantic acceptance was false. |
| Retrieval | A new observatory development retrieval returned cosine similarity `0.715690744565332`. A separate owner-scoped PostgreSQL query over the stored embedding and actual query vector returned the identical value. One historical development chunk returned null. The other owner received 404 for both graphs, and missing and invalid credentials received 401. |
| Execution history | An owner query matched the development graph using status, recorded capability policy, inclusive lower and exclusive upper timestamps, uppercase task text and limit 1. Mismatched status, policy, a literal percent character, an exclusive end bound and offset 1 each returned an empty page. Oversized limit and offset returned 422. The other owner's identical query returned an empty page. |
| Authentication and aggregate scope | Anonymous and invalid credentials received 401 on system telemetry, NLI, retrieval and history. The authorized owner could read the aggregate, the other owner received 404 and anonymous access received 401. The response exposed the aggregate projection. |
| Consolidated backend regression | **178 passed, seven warnings, zero failed or skipped** in 322.31 seconds with all documented live flags and `NEUROROUTE_CONSOLIDATED_LIVE=1`. This covers the eight earlier offline failures and the real larger-model cancellation case through the running API. |
| Authenticated Playwright | **Seven passed** in 1.6 minutes against the existing production build. This includes real graphs and SSE, benchmark publication, cancellation, fixed models, evidence retrieval and owner isolation, the signed-in revision fixture, and symbolic escalation. Earlier frontend ESLint, strict TypeScript, 10 Vitest and production build results remain applicable. |
| Working-tree integrity | All 14 Phase 2B model payloads matched the approved manifest. All 10 entries in each retained Phase 5A manifest matched, including both summaries and protocol evidence. The tracked artifact and frozen dataset diff against HEAD was empty. |
| Security and exclusions | Exact comparison found zero existing owner-token matches and zero protected configuration value matches across 54 frontend source and static files. The earlier static restricted-material scan still applies to the same build. Git diff whitespace checks passed. |

The eight earlier offline failures resolved with read access to `.env` and the existing Phase 2B model files. The original cancellation failure came from running the standalone lock-acquiring path alongside FastAPI. The consolidated rerun used the single running dispatcher and passed. Existing failure evidence is retained below.

Phase 5B was approved after all 21 engineering gates passed. Phase 6 awaits separate approval. The original joint performance hypothesis remains unsuccessful and R6 remains open.

The checkpoint includes two sanitized demonstration captures. [Public landing](images/phase5b/landing.png) · [Mobile Resource Analytics with synthetic data](images/phase5b/resources-mobile-fixture.png)

[Live graph capture (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Live escalation capture (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Authenticated benchmark capture (source reference)](PUBLIC_RELEASE.md#omitted-material)

## Earlier finalization pass

All four requested feature gaps were implemented. This earlier pass recorded the checks possible with the access restrictions then in effect.

| Feature | Delivered and observed |
| --- | --- |
| Live host telemetry | Authenticated `GET /api/v1/system/resources`. Resource Analytics distinguishes host-wide and execution observations. The 200 ms CPU window and two-second NVIDIA command share a 15-second cache. One direct Windows sample recorded 9.6% CPU, 89% RAM, 1,695,952,896 bytes available, 0% GPU, 0 of 6,144 MiB VRAM and 57 °C at 13:09:10 UTC on 2026-12-05. Metrics are nullable. |
| Standalone CPU NLI | Authenticated `GET /api/v1/system/nli`. Overview distinguishes registration, prerequisite availability, unavailable prerequisites and the last initialized, initialization-failure or execution-failure outcome. Health reads dispatch no inference. A real CPU worker transitioned from available to initialized on a synthetic premise and claim. Numerical reliability is unset and semantic acceptance is disabled. |
| Retrieval similarity | Authenticated, owner-scoped `GET /api/v1/graphs/{id}/retrieval` exposes typed journal rows. New results record one minus pgvector cosine distance. Historical rows can have null scores. Evidence and Verification Inspector display the metric independently of factual verification and calibrated confidence. Live database execution of the new projection remains unverified in this pass. |
| Execution History | The existing authenticated graph collection applies status, policy, timezone-aware date bounds, literal case-insensitive task search and bounded pagination server-side. Task text stays out of summary responses. Focused API tests exercised validation and owner-bound arguments. Browser tests exercised filter submission, pagination and empty, loading and error states. |

### Earlier regression results

| Check | Final result |
| --- | --- |
| Frontend ESLint and strict TypeScript | Passed. |
| Vitest | 10 passed in two files. |
| Production Next.js build | Passed, including TypeScript, static generation and route compilation. |
| Playwright production Chromium | Two passed, seven live or live-sign-in cases skipped. The public landing used the production application. Authenticated screen review used explicitly synthetic fixture responses. |
| Focused backend | Seven passed. Ruff lint and formatting passed for all 59 backend files. The ASGI tests exercised anonymous rejection, shared system observations without owner data, retrieval ownership with two synthetic principals, nullable scores, and history validation. |
| Full backend with live flags unset | 139 passed, 31 skipped, eight failed, two warnings. Four failures occurred opening the protected `.env`. Four model-related failures occurred with the Phase 2B payloads inaccessible, including the dependent shadow-policy assertion. |
| Consolidated live backend | Attempted with all documented live flags and fail-fast. The first cancellation integration test stopped opening the protected `.env`. The focused consolidated larger-model cancellation attempt stopped opening its existing owner token. The credential-backed owner and database paths remain pending. |
| Model and benchmark integrity | All 14 approved model blobs match their manifest and current Git index. Working-tree SHA-256 verification is blocked by the existing model directory ACL. Both Phase 5A summary SHA-256 digests match their retained manifests, and `artifacts/phase5a` has no working-tree diff. |
| Exclusion checks | No credential-pattern matches in 85 app source and emitted assets. No restricted benchmark path-marker matches across 54 frontend source and emitted assets. Private configuration, runtime files and build outputs have no tracked entries. Exact owner-token matching remains unverified because of the token ACL. |

The earlier larger-model cancellation failure was configuration-related. With FastAPI already holding the exclusive dispatcher lock, the standalone branch attempted to acquire a second lock. The previous 28.44-second successful rerun used `NEUROROUTE_CONSOLIDATED_LIVE=1`, which selects the running API. The final attempt reached that branch and stopped at token access before any request was sent. There is no evidence here of an intermittent cancellation defect.

### Browser captures

The final production browser reviewed the landing page, desktop shell, dark and light themes, Graph Studio, Benchmark Laboratory, verification, escalation, Evidence, Resource Analytics and Execution History. It checked the mobile resource page for horizontal overflow and verified loading and error messages. The theme icon now follows the persisted theme after a reload.

| Surface | Capture under `.runtime/studio-final/` |
| --- | --- |
| Public landing | [landing.png (source reference)](PUBLIC_RELEASE.md#omitted-material) |
| Desktop shell | [Dark (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Light (source reference)](PUBLIC_RELEASE.md#omitted-material) |
| Graph Studio | [Graph (source reference)](PUBLIC_RELEASE.md#omitted-material) |
| Benchmark Laboratory | [Benchmark (source reference)](PUBLIC_RELEASE.md#omitted-material) |
| Verification and escalation | [Verification (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Escalation (source reference)](PUBLIC_RELEASE.md#omitted-material) |
| Evidence | [Retrieved evidence (source reference)](PUBLIC_RELEASE.md#omitted-material) |
| Resource Analytics | [Desktop (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Mobile (source reference)](PUBLIC_RELEASE.md#omitted-material) |
| Execution History | [Results (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Empty (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Loading (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Error (source reference)](PUBLIC_RELEASE.md#omitted-material) |

### Routes and local startup

Public routes are `/` and `/login`. `/studio` redirects to Overview. Studio routes are `/studio/overview`, `/studio/playground`, `/studio/graph`, `/studio/routing`, `/studio/verification`, `/studio/escalation`, `/studio/benchmark`, `/studio/resources`, `/studio/history`, `/studio/evidence` and `/studio/settings`. Next.js serves `/api/session`, `/api/studio/[...path]` and `/api/studio-benchmark`.

Start Ollama and FastAPI in separate PowerShell windows using the existing model tags, runtime database configuration and workspace credentials. Use the optional locked NLI dependencies when the local verifier artifacts are provisioned.

```powershell
ollama serve
```

```powershell
Set-Location C:\dev\NeuroRoute
uv sync --locked --extra nli
uv run --locked --extra nli python -m backend.app.main
```

```powershell
Set-Location frontend
npm.cmd ci
$env:STUDIO_SESSION_KEY = node -e "process.stdout.write(require('node:crypto').randomBytes(32).toString('hex'))"
npm.cmd run build
npm.cmd run start -- --hostname localhost
```

Open `http://localhost:3000` with an existing workspace token.

## Checkpoint and provenance

| Item | Evidence |
| --- | --- |
| Repository and branch | `C:/dev/NeuroRoute`, `master` |
| Approved checkpoint | `d9ee51922b3289d99e9de4614e20ed566231b311` |
| Intake status | Clean when checked outside the sandbox. The sandbox reported apparent model deletions. |
| Model integrity | All 14 payloads in the existing checksum manifest matched outside the sandbox. |
| Phase 5A aggregates | Both summary SHA-256 digests match their retained manifests. Supplemental Studio data requires the owner publication and its expected result digest. |
| Storage | Existing owner-scoped database transactions and additive read endpoints. No migration. |

[Phase 5A report](PHASE_5A_REPORT.md) · [Graph API additions](GRAPH_API_CONTRACT.md)

## Primary benchmark

Each policy has 30 submissions. Capability routing showed an observed 3.3 percentage-point accuracy improvement, 13.2% mean latency reduction and 100% reduction in Qwen 7B dispatches against fixed 7B. Statistical superiority was not established.

| Policy | Correct | Mean latency |
| --- | ---: | ---: |
| A · Fixed Qwen 1.5B | 11/30 | 4.70 s |
| B · Fixed Qwen 7B | 18/30 | 12.88 s |
| C · Capability routing | 19/30 | 11.18 s |
| D · Capability with verification and escalation | 5/30 | 13.31 s |
| E · Learned with verification and escalation | 5/30 | 13.06 s |

D and E each abstained on 25 tasks. Five accepted answers were correct in each arm, with coverage of 5/30. That small accepted subset cannot establish general accuracy. The complete verified system missed the original joint target and R6 remains open. The original ablation incident and separate 85-slot recovery appear independently. Cross-wave comparisons use historical references.

## Implementation and files

- `frontend/app` contains public, login and Studio layouts and pages, theme CSS, authenticated session and proxy routes, and benchmark aggregate projection.
- `frontend/components` includes the shell and logo, feature views, graph, forms and application states. `frontend/lib` includes the API client, validators, journal decoder, graph layout, read hooks and examples.
- `frontend/tests`, `frontend/e2e` and the frontend configuration contain Vitest, Testing Library and Playwright coverage. `frontend/package-lock.json` records the resolved dependencies.
- `backend/app/api/graphs.py` adds authenticated identity, paginated history and evidence reads. `backend/tests/integration/test_live_studio_api.py` checks authentication and page bounds.
- `README.md`, `.gitignore`, this report, the project status, the requirements matrix, graph and benchmark contracts and the frontend and demo guides cover local operation and acceptance evidence.

| Dependency | Locked version |
| --- | --- |
| Next.js / React / TypeScript | 16.5.0 / 19.3.1 / 5.9.3 |
| Tailwind CSS / React Flow / Recharts | 4.3.5 / 13.0.3 / 3.11.3 |
| TanStack Query / Zustand / Zod | 5.108.4 / 5.1.0 / 4.6.7 |
| Lucide React / Motion | 1.88.0 / 15.0.1 |
| Playwright / Vitest / React Testing Library | 1.65.2 / 5.1.2 / 16.3.3 |

[Routes and architecture](FRONTEND_ARCHITECTURE.md) · [Authentication and API](FRONTEND_API_INTEGRATION.md) · [Design system](FRONTEND_DESIGN_SYSTEM.md) · [Demo guide](DEMO_GUIDE.md)

## Previously reviewed validation

The local backend reported database, model and dispatcher readiness. Production browser checks exercised SymPy arithmetic, a verified final answer, browser disconnection and Last-Event-ID replay, both fixed Qwen models, live cancellation, MiniLM evidence ingestion and retrieval, and cross-owner access rejection. The retrieval sample terminated with abstention. A four-token live arithmetic candidate triggered symbolic correction, revision 1 and an accepted exact result. A separate browser fixture exercised historical graph revision selection.

| Check | Result |
| --- | --- |
| Frontend lint, strict TypeScript, unit and integration tests | Passed. 10 Vitest cases. |
| Production build | Passed. Static landing and authenticated dynamic Studio routes. |
| Playwright | Seven passed in 1.3 minutes against the final production build. The focused live escalation check passed separately in 22.4 seconds. An earlier escalation test attempt timed out on its Task field selector. |
| Backend offline regression | 140 passed, 30 skipped, seven warnings. |
| Backend live regression | With the baseline live flag, 148 passed, 22 skipped, seven warnings in 87.08 seconds. Ruff lint and formatting passed. |
| Opt-in graph and verification regression | 21 passed in 198.15 seconds on the first pass. One cancellation case tried to acquire a second dispatcher lock while FastAPI was running. That case passed in 28.44 seconds on rerun using the repository's consolidated setting. |
| Git and artifact checks | Diff whitespace check passed. Approved model payloads verified. |
| Credential and restricted-data scan | No credential-pattern or original benchmark publication-marker matches. An exact credential comparison found zero owner-token matches across 53 application source and static asset files. |

A single local production landing navigation observed a 12 ms browser response start and 39 ms DOMContentLoaded. These are local smoke measurements. The 22 emitted JavaScript chunks totaled approximately 1.61 MB uncompressed across the application, including lazily loaded modules.

Theme-token contrast checks covered body text, muted text, accents and primary button text. The lowest measured pair was 8.65:1 in dark mode and 6.60:1 in light mode. Browser tests exercised a 390-pixel landing viewport and keyboard focus on the graph controls.

Browser captures in `.runtime/studio-playwright/` include `landing.png`, `live-symbolic.png`, `live-escalation.png` and `benchmark.png`. The graph captures use development calculations. The linked guides cover the dependency install, one-hour session setup and production and live browser commands.

[Local startup](../README.md#run-the-studio-locally) · [Testing commands](FRONTEND_TESTING.md)

## Acceptance gates

| # | Gate | Status |
| ---: | --- | --- |
| 1 | Workspace and checkpoint | Passed. Checkout, HEAD and all 14 working-tree model payloads verified. |
| 2 | Architecture and dependencies | Passed. Strict TypeScript, locked dependencies and production build. |
| 3 | Design system and responsive shell | Passed fixture browser review on desktop and mobile. Persisted light and dark themes render the corresponding icon. |
| 4 | Public landing and scientific claims | Passed browser assertions on the production landing and narrow viewport. |
| 5 | Authentication and integration | Passed live checks with two owners, missing credentials and invalid credentials. |
| 6 | System overview | Passed. The authenticated endpoint reported a real initialized NLI worker. System-wide active counts remain unavailable. |
| 7 | Playground | Passed live compilation, execution, fixed runs and cancellation. Learned mode requires authorization. |
| 8 | Graph Studio | Passed live symbolic rendering and the signed-in historical revision fixture. |
| 9 | SSE replay and reconnect | Passed live interrupted-stream replay and final recovery. |
| 10 | Routing intelligence | Passed recorded policy and default capability checks. Explicit computation graphs can lack a routing decision. |
| 11 | Verification inspector | Passed live exact acceptance and evidence abstention checks and the score-inspector fixture. Numerical reliability is unset and semantic acceptance is disabled. |
| 12 | Escalation and revisions | Passed real symbolic correction and signed-in revision navigation. |
| 13 | Evidence and retrieval | Passed live owner-scoped ingestion, positive similarity, historical null and cross-owner denial. |
| 14 | Benchmark Laboratory | Passed live authenticated primary and recovery rendering and aggregate isolation. |
| 15 | Resource analytics | Passed authenticated Windows sampling and production rendering checks. Per-execution GPU attribution and model-switch totals remain unavailable. |
| 16 | Execution history | Passed persistent filtering, bounded pagination, cross-owner isolation and browser refresh checks. |
| 17 | Demo experience | Passed the documented example workflow. Structural retry and budget rejection depend on runtime findings and admission. |
| 18 | Accessibility and responsiveness | Passed targeted checks for labels, graph controls, theme reload, mobile overflow and feedback states. |
| 19 | Unit and browser tests | Passed. 178 consolidated backend, 10 Vitest, two offline browser and seven authenticated browser cases. |
| 20 | Build, security and compatibility | Passed. Production build, exact credential comparisons, restricted-material scan, working-tree checksums and live isolation checks. |
| 21 | Documentation and Phase 6 readiness | Passed engineering review criteria. Phase 6 remains gated by explicit approval. |

The host sampler supports Windows CPU and RAM and NVIDIA GPU device index 0 when available. CPU NLI readiness reflects the last worker observation in the current backend process. Historical retrieval records can lack measurements. Direct component runs remain inspectable by URL. Production hosting requires owner access, a private session key, HTTPS and deployment verification.
