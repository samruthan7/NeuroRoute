# Operations runbook

Start from the [deployment guide](DEPLOYMENT_GUIDE.md). Keep the laptop awake and use one foreground process per service. Check port ownership before startup. Stop each foreground service with Ctrl+C and allow the graph and worker cleanup paths to finish. For Compose use `docker compose stop` and retain the dispatch volume.

| Signal | Interpretation and action |
| --- | --- |
| `/healthz` fails | Confirm the exact app process is running and loopback port 8000 is free. |
| `/readyz` reports database false | Check access to the authorized Session Pooler, provider certificate, restricted role and DNS. Never fall back to an insecure configuration in strict mode. |
| Provider readiness fails | Verify the approved Ollama service and all three tags. Check model digests in preflight. |
| Dispatcher unavailable | An uncertain dispatch marker can block inference. Stop NeuroRoute, restart the intended Ollama instance to clear provider work, confirm it is idle, and follow the existing manual marker recovery procedure. Never clear a marker on automatic startup. |
| NLI available but unobserved | The process found prerequisites. Run a development evidence example to observe a short-lived CPU worker. Readiness does not imply semantic acceptance. |
| SSE drops | Leave the graph running and reopen its execution page. Snapshot and Last-Event-ID replay reconcile durable events after interruption. |
| Laptop sleep or network interruption | Restore connectivity, check readiness and inspect the last journal before retrying. Use the existing idempotent submission mechanism. |
| HTTP 429 | Honor Retry-After. Wait for the minute window to reset. Cancellation stays available within general server capacity. |

Record request IDs, execution IDs, health booleans and event transitions when opening an incident. Never copy task contents or credentials into shared logs. Keep the Phase 5B checkout available for application rollback. No schema migration is required for Phase 6. Stop the current dispatcher before rollback and preserve its journal state and safety marker.
