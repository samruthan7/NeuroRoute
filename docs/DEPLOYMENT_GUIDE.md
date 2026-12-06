# Deployment guide

Use Windows-native inference for the demonstration. Run one Ollama service and one NeuroRoute dispatcher. PostgreSQL and pgvector use the existing authorized Supabase project. Use separate terminals for backend and Studio. The [operations runbook](OPERATIONS_RUNBOOK.md) covers recovery and verification.

## Configuration

| Variable | Scope and purpose |
| --- | --- |
| `NEUROROUTE_MODE` | Backend defaults to development. Demo is loopback-only, reads restricted `.env.runtime`, and enables write quotas. The native production launcher injects the protected `.env.production` profile into the process environment. Production binds to `127.0.0.1:8000`. Container binds inside a private Docker network. Production and container require `verify-full`. |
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
| `STUDIO_NGROK_PASSWORD` | A separately generated 32-byte random value encoded as 64 hex characters. Set only for the assigned ngrok HTTPS domain. Store the matching value in ngrok Secrets and the Studio server environment. |
| `STUDIO_BENCHMARK_ID` | Optional authorized aggregate publication UUID. |
| `STUDIO_STANDALONE` | Set to 1 at build time for container packaging. |
| `NLI_ASSETS_PATH`, `DATABASE_CA_PATH` | Compose host paths for the read-only NLI asset directory and verified CA file. |
| `NEUROROUTE_*_LIVE_TESTS`, `NEUROROUTE_LIVE_TESTS`, `NEUROROUTE_CONSOLIDATED_LIVE`, `STUDIO_LIVE_TESTS` | Explicit test opt-ins. Normal CI leaves these unset. |

Use the sanitized root templates and [Studio template](../frontend/.env.studio.example). Backend owner bearers are issued by the existing admin workflow and entered at Studio sign-in. Never copy development tokens into hosted variables. The frontend has no `NEXT_PUBLIC_*` secret or API origin setting. An authorized demo workspace would require a separately provisioned identity, isolated data, disabled learned authorization by default, and a bounded access window.

## Windows-native startup

Install Python 3.12, uv, Node 24, npm, Git and the approved Ollama build separately. Use the existing authorized database and provider. From the checkout:

```powershell
uv sync --locked --extra nli
.\scripts\studio.ps1 preflight
.\scripts\studio.ps1 backend
```

In the Studio terminal, build before starting. Generate the session key into the process environment without printing it.

```powershell
Set-Location C:\dev\NeuroRoute\frontend
npm.cmd ci
npm.cmd run build
$env:STUDIO_SESSION_KEY = node -e "process.stdout.write(require('node:crypto').randomBytes(32).toString('hex'))"
..\scripts\studio.ps1 frontend
```

From the root run `.\scripts\studio.ps1 health` when both local services are running. Open `http://localhost:3000`. Use Ctrl+C in each owned terminal to stop.

### Stage 4 production backend

From a fresh PowerShell in the checkout, start the backend with `.\scripts\studio.ps1 backend-production`. The launcher loads the ignored, access-controlled `.env.production` on every invocation and sets `NEUROROUTE_MODE=production`. Keep inherited database and mode variables out of the launch shell. The cutover backup of the prior runtime profile is stored as `.runtime/stage4-runtime-before-cutover.env` under the same access controls.

Use the exact DNS name from Supabase's Session Pooler panel, port 5432 and the restricted `neuroroute_app` login with its pooler qualifier. Set `sslmode=verify-full` in the DSN and `PGSSLROOTCERT` to the absolute path of the dashboard-downloaded `prod-ca-2021.crt`. The verified certificate subject was Supabase Root 2021 CA and its SHA-256 fingerprint was `807025ad50d4ed219d2c9c7d299c004f824eb00cf7f65afef607d07b72e6cafa`. Keep project SSL enforcement enabled. The backend checks transport on its own production connection before binding and logs the PostgreSQL TLS protocol. The Stage 4 startup reported TLS 1.3. [Supabase SSL enforcement](https://supabase.com/docs/guides/platform/ssl-enforcement)

For a backend-only health check, use PowerShell from a second terminal.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/healthz -TimeoutSec 6
Invoke-RestMethod http://127.0.0.1:8000/readyz -TimeoutSec 6
```

Before a restart, pause submissions, check for active executions and allow the current process to finish. If a later startup fails, restore the last known working strict profile and verified CA, then retry. Keep SSL enforcement and hostname verification enabled during recovery.

### Stages 5 and 6 ngrok and Vercel review

This is a prepared configuration that requires separate approval to activate. An adult parent or guardian must review the public-access setup and operate ngrok using their own eligible account. ngrok requires an individual operator to be at least 18. The adult should also confirm who will operate the Vercel project under its eligibility rules. Share this runbook for review without sharing any credentials. [ngrok terms](https://ngrok.com/tos) · [Vercel terms](https://vercel.com/legal/terms)

The browser sends requests to Vercel Studio. Studio sends ngrok Basic Auth to the configured HTTPS gateway and carries the FastAPI owner bearer in a separate header. The checked-in policy authenticates Studio, restricts methods and paths, applies rate limits, moves the owner bearer back to `Authorization`, and removes gateway and temporary headers before forwarding. FastAPI continues to authenticate the owner and enforce RLS. The ngrok agent forwards only to `http://127.0.0.1:8000`. Keep Ollama, PostgreSQL, the ngrok inspection interface and other local services outside the gateway. [ngrok Basic Auth](https://ngrok.com/docs/gateway/traffic-policy/actions/basic-auth) · [ngrok Traffic Policy](https://ngrok.com/docs/gateway/traffic-policy/index)

#### Adult operator setup and approval

1. In a fresh PowerShell, run `ngrok version` and `ngrok config check` using the adult operator's agent configuration. If the agent is installed through WinGet and missing from PATH, reopen PowerShell or use its verified WinGet executable path. Confirm the adult's assigned HTTPS development domain, agent credential and available quota in the dashboard. A local configuration check verifies syntax. The first approved agent registration verifies authentication.
2. In ngrok, confirm Full Capture is off, retain metadata only, and avoid logging headers, query values and request bodies. Create vault `neuroroute` and secret `studio-gateway-password`. Generate a fresh 32-byte random password encoded as 64 hex characters with a password manager. Place it in the vault and the Vercel secret below using protected inputs. Keep the ngrok agent authtoken on the adult operator's machine. [ngrok vaults](https://ngrok.com/docs/gateway/traffic-policy/secrets) · [Traffic Inspector capture](https://ngrok.com/docs/obs/traffic-inspection/http-requests)
3. Review [the proposed ngrok Traffic Policy](../scripts/ngrok-traffic-policy.yaml), endpoint, demo owners, allowed sharing window and rollback. Confirm acceptance with the parent or guardian and obtain explicit approval before enabling the endpoint or deploying the integration.

#### Vercel production settings

Configure this project with `frontend` as its Root Directory and Fluid Compute enabled so the Node.js proxy can use its configured 150-second maximum. Add these variables under **Project → Settings → Environment Variables → Production**. Mark both credentials sensitive. Use the exact canonical origin, without a path. [Vercel function limits](https://vercel.com/docs/functions/limitations) · [Vercel streaming](https://vercel.com/docs/functions/streaming-functions)

| Variable | Production value |
| --- | --- |
| `STUDIO_MODE` | `production` |
| `STUDIO_ORIGIN` | `https://neuro-route-orpin.vercel.app` |
| `NEUROROUTE_API_ORIGIN` | The adult operator's assigned `https://<name>.ngrok-free.dev` or supported ngrok HTTPS origin |
| `STUDIO_SESSION_KEY` | Existing strong production session key, or a separate 32-byte random hex value for a first setup |
| `STUDIO_NGROK_PASSWORD` | The value in the ngrok vault, distinct from the Studio session key |
| `STUDIO_ACCESS_CLIENT_ID`, `STUDIO_ACCESS_CLIENT_SECRET` | Leave unset for ngrok. Keep the pair together if using Cloudflare instead. |

Keep the gateway secret, owner tokens, agent token and database credentials out of `NEXT_PUBLIC_*` variables, source, screenshots and deploy logs. Use separately authorized test owners. Keep `STUDIO_BENCHMARK_ID` unset unless an aggregate publication has already been approved. Save the current Vercel deployment ID and configuration for rollback. In **Firewall**, use the project's rate limiting rule for `POST /api/session`, keyed by client IP at 10 requests per 60 seconds, with a 429 action. Check that this fits the project's existing firewall rules before applying it. The ngrok policy gives authenticated gateway traffic 120 requests per minute, with a separate bucket for cancellation. FastAPI retains its 16 KiB body ceiling, concurrency caps, and per-owner and global write quotas. [Vercel WAF rate limiting](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting) · [ngrok rate limit action](https://ngrok.com/docs/gateway/traffic-policy/actions/rate-limit)

#### Approved launch and validation

1. Verify the native backend's loopback listener, liveness and readiness. Keep one Ollama dispatcher. From the checkout, the adult operator runs this in an owned foreground PowerShell after approval, replacing the example URL with their assigned domain.

   ```powershell
   ngrok http http://127.0.0.1:8000 --url https://YOUR-ASSIGNED-DOMAIN.ngrok-free.dev --traffic-policy-file scripts/ngrok-traffic-policy.yaml --inspect=false
   ```

2. Before deploying Studio, verify the direct gateway fails closed. Check that a request with no gateway credential, a wrong gateway password or an owner bearer alone cannot reach `/api/v1/session`. With valid gateway credentials, verify a missing, duplicate or invalid owner header gets 401, a valid owner can read their session, and `/docs`, `/openapi.json`, `/v1/runs` and an unapproved method get 404. Use a client that reads secrets privately and prints status codes only. For direct probes, use the documented ngrok warning-skip header so an interstitial cannot be mistaken for a successful API response. Stop the endpoint immediately if the policy does not compile or any denial fails. [ngrok free browser warning](https://ngrok.com/docs/faq/browser-warning) · [ngrok agent endpoint policies](https://ngrok.com/docs/gateway/traffic-policy/getting-started/agent-endpoints)
3. After separate approval to publish, use a reviewed frontend-only export with a top-level `frontend` directory matching the project's Root Directory. From the export root, run `vercel link` and select the existing project that owns `neuro-route-orpin.vercel.app`. Run `vercel deploy --prod`. Keep local environment files, the research checkout and runtime artifacts out of the export. Confirm the new deployment serves the canonical Studio origin. In an anonymous browser, verify the Studio API returns 401 and a wrong Origin on write returns 403. Sign in as owner A with an authorized test token. In a separate browser profile sign in as owner B. Submit a short development prompt as A and verify a completed, persisted result. As B, verify the same run or graph ID and its telemetry or event stream return 404. [Vercel CLI deploy](https://vercel.com/docs/cli/deploy)
4. Run a small graph and confirm the event stream returns `text/event-stream` with incremental events and keepalives. Disconnect and reconnect using the last event ID. Verify event replay and snapshot reconciliation. Cancel a separate active graph and confirm the terminal cancelled state. Check oversized writes return 413, throttled sign-ins return 429, and the network panel and public bundles contain no gateway credentials.
5. To shut down, stop accepting new demo work, let executions settle or cancel them as their owner, then press Ctrl+C in the adult operator's ngrok terminal. Confirm the endpoint no longer reaches FastAPI. If validation fails, stop ngrok first and roll back to the saved Vercel deployment and prior environment configuration. Leave the strict local backend running. If a gateway credential was exposed, revoke it through both secret stores before another launch.

#### Cost and capacity

ngrok lists Free at $0 with one assigned development domain, up to three online endpoints, 20,000 HTTP requests and 1 GB outbound per month, 4,000 HTTP requests per minute, and 15 Traffic Policy rules per policy. The published one-time $5 credit applies to metered policy usage. Verify the remaining credit and active limits in the adult operator's dashboard before approving the demo. ngrok lists Hobbyist at $10/month and Pay-as-you-go at $20/month plus additional usage. Vercel Hobby is $0 for eligible personal non-commercial usage within its quotas and Pro starts at $20/month. Check the deployed project's actual plan, Fluid Compute, WAF and usage settings. Keep paid upgrades outside this approval. The laptop must stay awake with the backend, Ollama and agent running for the approved demo window. [ngrok pricing](https://ngrok.com/pricing) · [ngrok limits](https://ngrok.com/docs/pricing-limits) · [Vercel Hobby](https://vercel.com/docs/plans/hobby) · [Vercel pricing](https://vercel.com/pricing)

### Final operator handoff

1. The parent or guardian reviews the gateway policy, demo owner scope, approved sharing window and rollback procedure. The adult operator confirms the eligible ngrok and Vercel accounts, available quota, approved hostname and assigned responsibilities. Record explicit approval before enabling public traffic. Use only disposable demonstration inputs and owner-scoped credentials.
2. Select the final frontend-only archive and verify the reported SHA-256. Extract to a clean workspace and inspect the top-level `frontend`, `artifacts/phase5a` aggregate-only paths and license. Keep the prior Vercel deployment ID. Follow the production environment table, configure the two matching secret stores and apply the sign-in firewall rule. Disable Full Capture and agent inspection. The archive builds from its lockfile and contains no runtime credentials, model payloads or raw evaluation data.
3. Verify `/healthz` and `/readyz` locally. The adult operator starts the one approved HTTPS agent endpoint to loopback FastAPI with the checked-in policy. Verify direct gateway denials before promoting the Vercel deployment. Run the automated smoke after the new deployment is serving its canonical hostname. Supply both test tokens and the gateway password at the hidden prompts.

   ```powershell
   uv run --locked python scripts/hosted_smoke.py --studio https://neuro-route-orpin.vercel.app --gateway https://YOUR-ASSIGNED-DOMAIN.ngrok-free.dev --check-waf
   ```

4. Use a separate review browser to observe real incremental SSE delivery, replay at the last cursor, cancellation, and provider latency. Confirm the recorded evaluation opens anonymously and owner-only actions still require sign-in. From a controlled fresh IP, confirm the configured Vercel sign-in rule returns 429 after the approved test threshold. Inspect metadata-only logging and verify hosted source and response headers omit credentials. Review the demo script for the recorded and live paths. If any denial or privacy check fails, stop ngrok first, roll back the frontend, and keep the strict local backend private.
5. Submit or publish only after the operator records the results and approval. The frozen benchmark evidence remains descriptive and R6 acceptance remains open.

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
