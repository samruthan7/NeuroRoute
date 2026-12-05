# Studio architecture

The Next.js App Router workspace lives in `frontend/`. The public landing and sign-in entry points are separate from the credential-gated Studio layout. Studio feature views use TypeScript with strict mode. Components compose accessible native controls with Tailwind CSS and theme tokens.

| Route | Function |
| --- | --- |
| `/`, `/login` | Public architecture and evaluation summary, workspace sign-in |
| `/studio`, `/studio/overview` | Studio entry redirect, readiness, standalone CPU NLI status, component registry, policy status and recent graphs |
| `/studio/playground` | Graph compilation and submission, fixed-component runs |
| `/studio/graph` | Typed DAGs, node details, historical revisions, final outcome and cancellation |
| `/studio/routing`, `/studio/verification`, `/studio/escalation` | Structured decisions, findings and escalation journal |
| `/studio/benchmark`, `/studio/resources` | Authenticated evaluation aggregates and historical resources, live host observations and separate execution telemetry |
| `/studio/history`, `/studio/evidence`, `/studio/settings` | Server-filtered graph history, bounded text ingestion and cosine similarity inspection, workspace session |

The `execution` URL parameter carries the selected graph across feature views and refreshes. Fixed model runs use the `run` parameter in Playground. TanStack Query caches authenticated reads for the active app instance. Zustand holds sidebar state. Browser storage holds only a display preference.

The graph is laid out in dependency order. React Flow renders only declared nodes and edges. The journal reducer snapshots each revision and carries forward only the node IDs recorded as retained. Recharts and React Flow are loaded on demand. The phase adds no database migration.

History uses the browser's local calendar to turn the date controls into an inclusive lower timestamp and an exclusive next-day timestamp. The browser requests one extra row to determine whether a next page is available. The verification inspector links score rows to the persisted retrieval steps. System telemetry remains visible without an execution selection.

[API and security](FRONTEND_API_INTEGRATION.md) · [Design system](FRONTEND_DESIGN_SYSTEM.md) · [Testing](FRONTEND_TESTING.md)
