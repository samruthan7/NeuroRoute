# Deployment guide

Use Windows-native inference for the demonstration. Run one Ollama service and one NeuroRoute dispatcher. Provision a dedicated PostgreSQL database with pgvector or use an authorized isolated project. Use separate terminals for backend and Studio. The [operations runbook](OPERATIONS_RUNBOOK.md) covers recovery and verification.

## Configuration

| Variable | Scope and purpose |
| --- | --- |
| `NEUROROUTE_MODE` | Backend defaults to development. Demo is loopback-only, reads restricted `.env.runtime`, and enables write quotas. Production is loopback-only and receives configuration from process environment. Container binds inside a private Docker network. Production and container require `verify-full`. |
| `DATABASE_URL`, `PGSSLROOTCERT` | Runtime role DSN and trusted CA file or supported libpq trust setting. Use the provider DNS hostname. The migration login is separate. |
| `MIGRATION_DATABASE_URL` | Only in an authorized migration shell. Demo, production and container reject it when present in the application environment. |
| `ROUTING_EXPERIMENTAL_OWNERS` | JSON array of approved owner IDs. Empty by default. Capability remains the default policy. |
| `OLLAMA_BASE_URL` | Default `http://127.0.0.1:11434`. Container mode requires the operator-selected `host.docker.internal` origin and an explicit port. |
| `OLLAMA_FAST_MODEL`, `OLLAMA_STRONG_MODEL`, `OLLAMA_EMBEDDING_MODEL` | Fixed approved tags from `.env.example`. |
| `OLLAMA_NUM_CTX`, `OLLAMA_NUM_PREDICT`, `OLLAMA_TEMPERATURE`, `OLLAMA_SEED`, `OLLAMA_CONCURRENCY` | Existing bounded decoding configuration. Concurrency is fixed at one. |
| `STUDIO_MODE`, `STUDIO_ORIGIN` | Frontend runtime validation mode and exact browser origin. HTTP only for local loopback. |
| `NEUROROUTE_API_ORIGIN` | Server-side upstream. Loopback or HTTPS in production. The Compose backend is an explicit private HTTP exception. |
| `STUDIO_SESSION_KEY` | Random 32-byte AES key as 64 hex characters. Rotate deliberately to invalidate sessions. |
| `STUDIO_ACCESS_CLIENT_ID`, `STUDIO_ACCESS_CLIENT_SECRET` | Optional paired server-to-gateway credentials, sent only to the configured HTTPS upstream, with redirects disabled. |
| `STUDIO_BENCHMARK_ID` | Optional authorized aggregate publication UUID. |
| `STUDIO_STANDALONE` | Set to 1 at build time for container packaging. |
| `NLI_ASSETS_PATH`, `DATABASE_CA_PATH` | Compose host paths for the read-only NLI asset directory and verified CA file. |
| `NEUROROUTE_*_LIVE_TESTS`, `NEUROROUTE_LIVE_TESTS`, `NEUROROUTE_CONSOLIDATED_LIVE`, `STUDIO_LIVE_TESTS` | Explicit test opt-ins. Normal CI leaves these unset. |

Use the sanitized root templates and [Studio template](../frontend/.env.studio.example). Backend owner bearers are issued by the existing admin workflow and entered at Studio sign-in. Never copy development tokens into hosted variables. The frontend has no `NEXT_PUBLIC_*` secret or API origin setting. An authorized demo workspace would require a separately provisioned identity, isolated data, disabled learned authorization by default, and a bounded access window.

## Windows-native startup

Install Python 3.12, uv, Node 24, npm, Git and the approved Ollama build separately. Provision migration and restricted runtime credentials using the checked-in templates and the administration commands in the README. Obtain the configured Ollama and CPU NLI assets as described below. From the checkout:

```powershell
uv sync --locked --extra nli
.\scripts\studio.ps1 preflight
.\scripts\studio.ps1 backend
```

In the Studio terminal, build before starting. Generate the session key into the process environment without printing it.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run build
$env:STUDIO_SESSION_KEY = node -e "process.stdout.write(require('node:crypto').randomBytes(32).toString('hex'))"
..\scripts\studio.ps1 frontend
```

From the root run `.\scripts\studio.ps1 health`. Open `http://localhost:3000`. Use Ctrl+C in each owned terminal to stop. For strict backend production set `NEUROROUTE_MODE=production`, inject the restricted verified DSN and approved CA into the process, and run the same backend script. The current provider requires further TLS trust-chain work before this strict mode reaches ready status.

## Model provisioning

Preserve the approved Ollama tags and validate full digests against the retained protocol. Model pulls by tag can resolve newer content. Use authorized known-good blobs when tags no longer match. Preflight verifies the Phase 2B and retained Phase 5A checksums and the three CPU NLI files. Copy the reviewed DeBERTa files from revision `a150876` into `.runtime/phase4-nli` under the names in the verifier's `CHECKSUMS` map. Obtain these from an authorized source and verify the pinned digests before startup. The worker verifies them again on initialization. No assets are downloaded by an application container. [Protocol manifest](../artifacts/phase5a/results-v1/protocol.json) · [NLI checksums](../backend/app/execution/nli.py)

Plan for the three provider models, a pinned CPU NLI bundle, npm and Python dependencies, and temporary image layers. The validated laptop has 6 GiB VRAM. Model residency and generation latency vary with Windows load. Do not add the 27B model to automatic routing or increase concurrency.

## Compose

On an approved Docker Desktop Linux engine, inject the four private inputs `DATABASE_URL`, `DATABASE_CA_PATH`, `STUDIO_SESSION_KEY` and `NLI_ASSETS_PATH` in the shell or an ignored environment file. Keep the existing single Ollama process. Check whether Docker Desktop can reach the configured host loopback service before use. If it cannot, use native mode until a private host relay has been reviewed.

```powershell
docker compose --env-file .env.example config --quiet
docker compose --env-file .env.example up --build -d
docker compose --env-file .env.example ps
docker compose --env-file .env.example stop
```

Only port 3000 is published on Windows loopback. The API is reachable by Studio on the Compose network. The backend needs outbound access to PostgreSQL and the provider. Preserve the named dispatch volume across rebuilds. Never run the native backend and Compose backend against the same Ollama instance simultaneously. The default stack does not mount owner aggregate publications. Mount a separately approved aggregate-only directory at `/app/.runtime/benchmark-publications` read-only if the demo requires it. Compose configuration was parsed locally. Image builds and container startup await a working Docker engine and verified provider CA.
