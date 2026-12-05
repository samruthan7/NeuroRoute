# Phase 6 release report

Phase 6 prepared a Windows-native engineering release and a private container alternative from approved master checkpoint `12771c7ce80d5dd0c9b47e6514c664b7b8c1b75d`. The release retains typed execution, capability routing by default, conservative verification, and the original adverse benchmark results. **R6 remains open.** No public service, paid infrastructure, database migration or Git push was performed.

## Environment and deployment

| Item | Observed |
| --- | --- |
| Checkout | `C:/dev/NeuroRoute`, master, clean at intake when verified with authorized model access. |
| Toolchain | Python 3.12.14 in the existing isolated test interpreter, uv 0.12.5, Node 24.21.0, npm 11.19.0 and Git. The inherited root virtualenv had an inaccessible interpreter. |
| Inference host | 15.23 GiB RAM, RTX 3050 Laptop GPU, driver 610.91 and 6,144 MiB VRAM. Ollama 0.40.21 on Windows loopback. All three registered digests matched. Provider model sizes were about 0.99 GB, 4.68 GB and 46 MB. Three pinned NLI files totaled about 96 MB and matched. |
| Storage and services | About 58.8 GB free at preflight. The existing Ollama occupied 11434 and the previous authorized backend occupied 8000. Those processes were identified before starting the new backend. GitHub CLI present. Vercel and cloudflared CLI commands not detected. |
| Docker | Docker CLI and Compose v5.6.1 installed. The engine pipe was unavailable, and WSL reported it was not installed. Compose rendered with synthetic settings. Image builds and container runtime remain pending. |
| Database | Restricted Supabase Session Pooler connected with client-side TLS. Hostname verification failed with both tested trust stores. The pooler-to-database session did not report TLS. Role grants and forced RLS were inspected without changing them. |

Use the native loopback demo for the deadline. The strict production and container profiles enforce hostname verification and remain blocked on provider CA and connectivity validation. Hosted App Router streaming and authenticated gateway options are documented as proposals. [Deployment](DEPLOYMENT_GUIDE.md) · [Architecture and seven diagrams](PRODUCTION_ARCHITECTURE.md) · [Database and application security](SECURITY_REVIEW.md)

## Release files and operations

- Backend and frontend Dockerfiles, a deny-by-default Docker context, and a private Compose network with a persistent dispatcher volume. Only the frontend publishes a loopback port.
- Sanitized backend, frontend and migration templates. Authenticated write admission, bounded database connections, frontend startup validation and security response headers.
- PowerShell preflight, backend/frontend startup and health scripts. Graceful operator shutdown and marker recovery are documented. [Operations](OPERATIONS_RUNBOOK.md)
- Offline GitHub Actions workflow and an explicit live workflow for an approved Windows runner. No hosted CI result is claimed. [CI guide](CI_CD_GUIDE.md)
- Reviewer-oriented README, sanitized captures, demo walkthrough, pitch and submission evidence. [Demo](DEMO_GUIDE.md) · [Submission](HACKATHON_SUBMISSION_GUIDE.md) · [Release checklist](RELEASE_CHECKLIST.md)

## Reproducibility and publication

The retained Phase 2B manifest verified 14 model payloads. Both Phase 5A waves verified 10 retained entries each. The three pinned NLI assets and three actual Ollama model digests matched. The artifact and frozen dataset diff against the approved checkpoint was empty. The original 150 primary outcomes, original ablation incident, and separate 85-submission recovery remain represented by their retained evidence. Private scoring inputs and raw protected outcomes are required for full reproduction and remain outside the container runtime.

The tracked tree, release additions, reachable historical blobs and final static bundle were scanned for credential patterns and exact current protected values. The initial signal in `backend/tests/unit/test_foundation.py` was an inert synthetic DSN targeting the unqualified fixture hostname. The final scan found zero credential candidates or exact protected value matches. Unknown previously rotated values require separate account-side review. No generated runtime directories were tracked.

**Publication is pending.** The tracked checkout contains held-out task inputs under `benchmarks/datasets/neuroroute-150-v1/`, a held-out audit under `artifacts/phase3/v1/`, and task-level live journals under `artifacts/phase4/`. Earlier development exports and Phase 5A preflight rows also require review. Keep this research checkout and its history private. Prepare a separately reviewed allowlisted export containing source, approved models, sanitized screenshots and retained aggregate evidence. Original NeuroRoute code uses Apache-2.0. Obtain approval for the reviewed export before pushing. [Licensing review](THIRD_PARTY_LICENSES.md) No research records or history were removed.

## Acceptance gates

| # | Gate | Status |
|---:|---|---|
| 1 | Approved checkpoint and workspace | Passed, including authorized preflight and artifact access. |
| 2 | Environment and deployment preflight | Completed. Docker engine and WSL unavailable. |
| 3 | Production configuration | Implemented with fail-fast checks. Strict provider readiness pending CA remediation. |
| 4 | Backend container definition | Implemented. Build and startup pending Docker. |
| 5 | Frontend container definition | Implemented. Native Next build passed, and Docker build remains pending. |
| 6 | Compose deployment | Configuration parsed. Runtime pending. |
| 7 | Inference compatibility | Passed approved digest and NLI asset verification, native live Qwen, MiniLM and SymPy execution. |
| 8 | Database security and TLS | Restricted role and forced RLS verified. Production transport acceptance pending. |
| 9 | Authentication and authorization | Passed native sign-in, anonymous rejection, and cross-owner retrieval, graph and aggregate isolation. Hosted access awaits approval. |
| 10 | Public resource protection | Local quota and request limits passed live. Public edge throttling and access policy await an approved target. |
| 11 | Reproducible local startup | Passed native startup and health using the existing installed runtime and assets. Clean-machine setup remains untested. |
| 12 | Hosted deployment architecture | Prepared. Public hosting remains unvalidated. |
| 13 | Secure connectivity | Gateway support and validation plan prepared. No tunnel provisioned. |
| 14 | CI/CD | Workflows defined. GitHub execution pending. |
| 15 | Observability and recovery | Existing request/bearer redaction, health, NLI status and durable recovery retained. |
| 16 | Model and benchmark integrity | Passed 14 model, 20 retained benchmark and three NLI file checks. |
| 17 | README and diagrams | Complete. |
| 18 | Demo and submission | Prepared, with local and recorded fallback. |
| 19 | Final regression and security | Passed the consolidated backend suite, authenticated Chromium and local credential scans. External validation is tracked separately. |
| 20 | Public repository safety | Reviewed. Tracked research inputs and journals require an approved export before publishing. |
| 21 | Documentation and release readiness | Native demonstration release prepared. Strict production, containers and public release remain conditional. |

## Validation results

ESLint, strict TypeScript, 12 Vitest cases, the offline uv lock check and the native Next.js production build passed. The frontend exited with code 1 without a production session key. The backend exited with code 1 before binding without the production DSN. Ruff lint and formatting passed. The consolidated backend suite passed **181 tests, zero failed or skipped, seven warnings** in 486.09 seconds with the documented live flags and a single dispatcher. Two offline Chromium checks also passed. The final demo profile and production Studio passed **eight Chromium checks** in 1.9 minutes, including seven signed-in cases. The browser exercised real Qwen, SymPy, retrieval, SSE and replay, cancellation, verification, automatic correction, history and authenticated aggregate access. The frontend returned CSP, permissions, frame and content-sniffing headers on its public landing.

A separate live demo smoke observed HTTP 200 liveness and readiness, 12 admitted symbolic compile requests, then HTTP 429 with Retry-After. The second owner could still compile. A cancellation request reached owner lookup after quota exhaustion, an oversized request returned 413, and an anonymous write returned 401.

## Remaining actions

1. Use the native demo for submission. Keep host and network available and prepare the recorded fallback.
2. Request the trusted provider CA and verify hostname validation. Obtain separate approval for any provider-side TLS enforcement change and verify the database leg independently.
3. If containers are needed, have the operator enable an approved Docker engine and verify private host Ollama access. Build and run both images and repeat the documented smoke.
4. Before public hosting or publication, approve the release export, third-party redistribution review, target account, gateway configuration and a restricted demo owner. Validate the hosted runtime through that gateway.

This report records validation of the private Phase 6 checkpoint. See the [public export notes](PUBLIC_RELEASE.md) for the evidence and checksums included in this snapshot.
