# Studio API integration

The server exchanges an existing owner-scoped FastAPI bearer token for a one-hour, AES-256-GCM encrypted HttpOnly cookie. SameSite Strict applies. HTTPS origins use Secure cookies. FastAPI resolves the token for every protected request and applies the existing database owner isolation. The frontend binds write requests to the configured Studio origin and forwards only enumerated endpoints and headers. Keep the session key and owner tokens local. Use HTTPS and protect both upstream and frontend application logs before hosting.

| Environment variable | Purpose |
| --- | --- |
| `STUDIO_SESSION_KEY` | Required 32-byte key encoded as 64 hexadecimal characters. Use a secret store for hosted deployments. |
| `STUDIO_ORIGIN` | Browser-visible origin. Defaults to `http://localhost:3000`. |
| `NEUROROUTE_API_ORIGIN` | FastAPI origin. Defaults to `http://127.0.0.1:8000`. |
| `STUDIO_BENCHMARK_ID` | Optional UUID of an owner-published aggregate benchmark. Defaults to the original Phase 5A publication. |

Graph submission uses a stable idempotency key across retries of the same pending payload. Fixed Qwen modes use the existing direct-run API and are shown with their separate run semantics. Graph requests use the compiler's supported capability or authorized learned modes. The backend enforces experimental authorization and graph budgets.

The browser first reads the authorized snapshot. It streams the journal over a same-origin fetch through a streaming proxy. The decoder checks graph identity, event IDs and order, suppresses duplicates and resumes with Last-Event-ID. On interruption it reconciles the snapshot and uses bounded backoff. A navigation away aborts the stream. Journal completion requires receipt of the terminal cursor or a terminal event with a temporarily unavailable snapshot.

| Authenticated GET | Response |
| --- | --- |
| `/api/v1/system/resources` | Host-scoped UTC sample, CPU and RAM utilization, available RAM bytes, and NVIDIA device 0 utilization, VRAM used, total and utilization, and temperature. Unavailable readings are null. |
| `/api/v1/system/nli` | Process-wide verifier registration, prerequisite availability, and last observed worker status and time. Reliability is null and semantic acceptance is false. |
| `/api/v1/graphs/{id}/retrieval` | Owner-only recorded retrieval batches with optional historical measurements represented as null. |
| `/api/v1/graphs` | Owner-only summaries with status, routing policy, date range, literal task substring, and bounded offset pagination. |

System responses contain host-wide observations shared by authenticated workspaces. They carry no owner data or host identifiers. Resource requests share a single in-flight sample and a 15-second cache. NLI health reads check local prerequisites and report observed initialization or execution outcomes from short-lived workers. They never dispatch inference.

The benchmark view requires a successful owner-scoped FastAPI publication read. The original result digest gates the supplemental projection from committed aggregate summaries. Public content contains explicitly approved Phase 5A highlights. The recovery wave and original infrastructure incident are independent sections. Private journals, scoring inputs and answer keys are outside both client code and the proxy allowlist.

[Graph API additions](GRAPH_API_CONTRACT.md) · [Benchmark contract](BENCHMARK_API_CONTRACT.md)
