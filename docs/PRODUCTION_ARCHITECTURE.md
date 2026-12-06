# Production architecture

## 1. System

```mermaid
flowchart LR
  Browser -->|same origin HTTPS or local loopback| Studio[Next.js Studio]
  Studio -->|bearer and SSE| API[FastAPI]
  API --> Graph[Typed graph executor]
  Graph -->|single dispatcher| Ollama[Ollama · Qwen and MiniLM]
  Graph --> Workers[Isolated SymPy and CPU NLI]
  API --> DB[(Supabase PostgreSQL and pgvector)]
  Graph --> DB
```

## 2. Routing

```mermaid
flowchart TD
  A[Task, budget and runtime observations] --> B[Capability and feasibility rules]
  B --> C{Authorized learned mode?}
  C -->|default| D[Capability scores]
  C -->|opt-in with checked artifacts| E[Correctness and latency estimators]
  E --> F[Rank feasible routes]
  D --> F
  F --> G[Selected component or abstention, with reasons]
```

## 3. Graph lifecycle

```mermaid
stateDiagram-v2
  [*] --> Compiled
  Compiled --> Queued
  Queued --> Running
  Running --> Revision: eligible correction
  Revision --> Running: retain declared nodes
  Running --> Terminal: complete, abstain, fail, timeout or cancel
  Terminal --> [*]
  note right of Running
    Persist node and graph events.
    Replay from Last-Event-ID.
  end note
```

## 4. Verification

```mermaid
flowchart TD
  A[Candidate output] --> B[Typed structure, exact checks and evidence provenance]
  B --> C[Optional CPU NLI relation signal]
  C --> D{Conservative decision}
  D -->|supported exact acceptance| E[Accept]
  D -->|eligible and budgeted| F[One symbolic, larger-model or retrieval revision]
  D -->|inconclusive or exhausted| G[Abstain]
  F --> B
```

## 5. Owner isolation

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Studio proxy
  participant A as FastAPI
  participant D as PostgreSQL
  B->>S: Encrypted HttpOnly session
  S->>A: Bearer
  A->>D: Authenticate hashed token
  A->>D: Set transaction-local owner and bind query parameters
  D-->>A: Owner-scoped results with forced RLS
  A-->>B: Authorized response through Studio
```

## 6. Deployment

```mermaid
flowchart LR
  U[Demo browser] --> N[Windows-native Studio and FastAPI]
  N --> O[Existing loopback Ollama]
  N --> P[Restricted Supabase Session Pooler]
  C[Proposed Compose stack] -.-> O
  C -.-> P
  V[Proposed hosted Studio] -.-> G[Approved HTTPS service gateway]
  G -.-> N
```

| Mode | Cost and setup | Security, streaming and demo fit |
| --- | --- | --- |
| A · Windows native | Existing GPU laptop and authorized database. Lowest setup. | Loopback-only application and provider, verified local SSE and replay. Requires network for Supabase. Choose for the demo. |
| B · Compose | Same GPU host, plus Docker engine, WSL or supported VM, private provider reachability and provider CA. | Backend has no published port. Frontend is loopback-only. Compose parses. Build and end-to-end runtime are pending. |
| C · Hosted Studio and local inference | Hosting and gateway plan dependent. Laptop must remain powered, awake and connected. | Keep session cookies and access headers server-side. Requires approved HTTPS gateway, access policy, streaming smoke, origin restrictions, edge throttling and reconnection checks. |
| D · Hosted Studio and cloud inference | Highest setup and cost. Needs dedicated GPU capacity and persistent dispatcher state. | Private backend and inference service, restricted database login, TLS and owner isolation. Availability improves with managed infrastructure and a validated single-dispatcher design. Proposed. |

Vercel supports App Router Node route handler streaming with a finite function duration. The Studio proxy declares 150 seconds. Confirm the actual plan and every intermediary timeout before enabling it. Graph execution remains in FastAPI and the existing browser reconnects and resumes by cursor when streams end. Verify an HTTPS preview with real long execution and reconnect tests. [Vercel streaming](https://vercel.com/docs/functions/streaming-functions) · [Vercel function configuration](https://vercel.com/docs/functions/configuring-functions)

An optional Cloudflare Access service credential can be forwarded from the Studio server to its configured HTTPS origin. An approved gateway would restrict the tunnel to FastAPI only and require the service credential as well as the existing owner bearer. Keep the Docker host, PostgreSQL and Ollama outside public routing. Validate idle SSE heartbeats and proxy buffering, edge quotas and failure reporting across the actual deployment. No gateway, tunnel or public preview was established. [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/) · [Cloudflare Access service tokens](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/)

## 7. Benchmark evaluation

```mermaid
flowchart LR
  A[Group split before route expansion] --> B[Development-only supervised outcomes]
  B --> C[Validation thresholds and artifact freeze]
  C --> D[Sealed held-out comparison · 150 primary outcomes]
  D --> E[Paired effects, bounds and original adverse finding]
  D --> F[Original ablation incident]
  F --> G[Separate recovery · 85 submissions]
  E --> H[Owner-approved aggregate publication]
  G --> H
```

## Public recorded Studio

Anonymous Studio launches redirect to a static recorded workspace. Replay position, scenario selection and budget controls exist only in browser memory. The workspace issues no owner credentials and submits no execution requests. Visitors share immutable public evidence and maintain independent playback state. The existing owner-authenticated Studio remains the live path.

The release projection selects five synthetic development cases from the checksummed Phase 4 paired journal. It includes typed node ports, event order, selected outcomes and measured fields, and omits owner IDs, document identifiers, vectors and raw private journals. Predictive estimates are labeled separately from measurements. The budget tool screens recorded candidates without invoking a provider. The Phase 5A aggregate remains byte-for-byte unchanged.

The optional public readiness endpoint is read-only and uses a dedicated server-only status token. Leaving it unset keeps the recorded demo independent of backend availability. Live guest work requires an approved inference host, expiring owner credentials, durable per-owner and global admission limits, and tested cleanup and RLS isolation. The public recorded build does not enable anonymous live jobs.
