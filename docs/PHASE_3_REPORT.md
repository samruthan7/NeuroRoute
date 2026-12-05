# Phase 3 engineering report

Phase 3 extends Phase 2D commit `265106f` in `C:/dev/NeuroRoute`. The capability policy remains the default, and learned execution retains the existing owner allowlist.

## Migration and security

The authorized migration and runtime settings pointed to the same dedicated Supabase endpoint and used separate identities. Read-only preflight confirmed TLS, pgvector 0.8.2, predecessor `0003_dispatch_revision`, and no pre-existing graph tables. Preflight counted 535 runs, 1,605 run events, 535 node attempts and 40 benchmark results.

The migration identity applied only `0004_graphs` in the Alembic transaction. The reviewed upgrade creates four tables and their indexes, constraints, owner policies and grants. An upgrade error rolls back the transaction. The downgrade is guarded to retain evidence. The postflight confirmed the new revision, all four forced RLS policies, and no runtime superuser, RLS bypass or application-schema CREATE privilege. The runtime has SELECT and INSERT on the new tables and column-limited UPDATE on graph status and cursor. It cannot update definitions or delete or truncate these tables. Postflight legacy counts were 541 runs, 1,623 events, 541 attempts and 40 benchmark results while the live test run was adding development records. A separate reconciliation matched 310 previously persisted runs and their measurements.

The authorized fixture owner saw its graph, 22 events, document and chunk. The other owner and missing owner context saw zero matching rows across all four tables. Invalid owner context raised a database error and failed closed. Cross-owner graph reads, event streams, revisions, cancellation, and evidence compilation returned 404. [Migration verification (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Live evidence and isolation (source reference)](PUBLIC_RELEASE.md#omitted-material)

## Ollama

The previous provider log recorded a CUDA discovery watchdog timeout and a Qwen runner startup failure. The first live rerun found a stale dispatch marker after an Ollama process restart. After confirming the replacement provider was newer than the marker, no models were resident, and the verification backend had stopped, the stale marker was cleared. Readiness recovered. NVIDIA reported an RTX 3050 Laptop GPU with 6,144 MiB VRAM. Qwen 1.5B later showed 100% GPU residency at the configured 2,048 context. Qwen 7B reported mixed CPU/GPU residency. Both Qwen sizes and MiniLM completed real inference in the live regression. The graph, evidence and fixed-run paths share the existing serialized dispatcher. No model substitution or configuration change was made.

## Graph families and development results

| Family | Live path | Evidence |
| --- | --- | --- |
| Symbolic | Analysis → isolated symbolic calculation → formatting | Five correct results |
| Language | Analysis → selected route → Qwen → formatting | Three correct results, including a two-token cap |
| Assisted | Symbolic calculation → Qwen explanation → exact-result formatting | Exact result 27 retained |
| Evidence | Analysis → MiniLM → pgvector → evidence selection → Qwen → citations | Correct call sign ARROW with source document and chunk IDs |
| Parallel | Analysis → two independent symbolic branches → aggregation | Both cases correct. Both branches started before either completed |

The fixed 15-case panel produced 12 correct successful computations, zero incorrect successful computations, one expected invalid-expression failure, one expected attempt-budget rejection and one expected deadline timeout. Evidence used the same panel question through the migrated API and a synthetic fixture. The original traces, failed attempts and local rerun's evidence placeholder are retained. The summary links each case to the corresponding real trace. [Panel summary](../artifacts/phase3/v1/panel-summary.json) · [Original panel (public projection)](../artifacts/phase3/v1/local-panel.public.jsonl) · [Local rerun (public projection)](../artifacts/phase3/v1/local-panel-rerun.public.jsonl)

In the panel, the cold Qwen 1.5B case took 4.94 s end to end and the following warm case took 177 ms. The restricted case generated two tokens. Evidence ingestion used real MiniLM with 384 dimensions and took 5.23 s. Reported embedding model load was 5.05 s, and Qwen 1.5B was no longer resident afterward. In the evidence graph the embedding node took 4.46 s, the retrieval node 1.42 s and Qwen generation 6.15 s including 5.04 s measured load. The Qwen node generated 13 tokens. Graph wall time was 23.55 s with journaling and scheduling. The graph wall sample is independent of the sum of node timings. Direct vector queries returned one owner match, zero cross-owner matches and zero matches for an unknown document. [Live evidence trace (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Vector verification](../artifacts/phase3/v1/retrieval-verification.json)

## Durable lifecycle

Manual revision 1 replaced the symbolic expression for 42 with an expression for 49, preserved the analysis checkpoint and retained the original immutable definition. A transaction appended the revised definition using a compare-and-set on the journal cursor. The endpoint scopes revision keys to the graph and checks the original expiry, attempts and conservative token reservations. Same-key replay returned the existing revision. A separate live revision appended a second symbolic calculation, preserved both analysis and the original 42 result, and produced the validated aggregate [42, 72]. [Branch revision trace (source reference)](PUBLIC_RELEASE.md#omitted-material) Explicit cancellation was owner-scoped and idempotent, with one committed terminal cancellation event. The event states that external termination was unconfirmed. [Revision and cancellation trace (source reference)](PUBLIC_RELEASE.md#omitted-material)

A verification runner interrupted a real graph after analysis completed, then launched a fresh backend. The committed analysis result was retained. One started symbolic branch with no durable result was marked uncertain and skipped on recovery. The other branch had been queued and completed once after restart. The reducer was skipped because it lacked one result. The graph ended as failed, with exactly one terminal event. SSE replay preserved the committed prefix, all 17 ordered cursors and the suffix after reconnect. This verifies partial recovery and failure visibility. Backend journaling cannot guarantee exactly-once external computation when the process stops after dispatch and before result persistence. [Restart replay (source reference)](PUBLIC_RELEASE.md#omitted-material)

## Regression and held-out protection

The first full live suite completed with 80 passes, 4 failures and zero skips while the stale marker was present. After recovery, the full live suite completed with 86 passes, zero failures and zero skips. The final full suite, including the branch-addition test, completed in 256.13 seconds with 87 passes, zero failures and zero skips. It emitted six existing scikit-learn optimizer warnings. The held-out data files are unchanged. The read-only audit checked all 30 held-out IDs and 90 reserved run keys, with zero reserved runs and zero benchmark outcome rows. No held-out tasks were executed. [Held-out audit (source reference)](PUBLIC_RELEASE.md#omitted-material)

## Acceptance gates

| Gate | Evidence |
| --- | --- |
| 1. Additive migration | 0004 applied and catalog, count, TLS and legacy reconciliation checks passed |
| 2. Primary Ollama models | Real Qwen 1.5B and 7B calls completed |
| 3. MiniLM and vector search | Real 384-dimensional vector ingestion and pgvector synthesis completed |
| 4. Five graph templates | All five completed on real components |
| 5. Durable revisions | Real symbolic replacement and branch addition persisted and replayed |
| 6. Restart recovery | Retained a checkpoint, resumed safe work and classified uncertain work after actual process interruption |
| 7. Cancellation | Authorized cancellation produced one terminal event and repeat calls returned the same state |
| 8. SSE replay | Contiguous persisted cursors verified across reconnect and restart |
| 9. Owner isolation | Positive owner access and negative other-owner and invalid-context checks exercised |
| 10. Execution budgets | Attempt rejection, timeout and a two-token cap exercised. Revision admission uses remaining budgets |
| 11. Previous phases | Full live suite passed after provider recovery |
| 12. Held-out protection | Dataset unchanged and zero reserved outcomes across the 30 held-out identifiers |
| 13. Critical blockers | Migration and provider blockers resolved for the tested scope |

All 13 completion gates passed for the tested Phase 3 scope. The user approved Phase 3 after reviewing the engineering acceptance report.

## Scope and limitations

Phase 3 supports one manual revision per graph. The request can replace a symbolic computation or add a second symbolic branch and rewire the reducer. The compiler owns all new node and edge definitions. Recovery is triggered by an authenticated graph read and runs in the single-dispatcher model. Terminal journal cleanup can extend past the monotonic execution cutoff. Critical-path decomposition and a separately tunable aggregate compute proxy remain unavailable. Graph checkpoints use owner-scoped journal payloads. Neither citations nor a correct development result establish scientific performance or calibrated confidence.

Implementation files are in `backend/app/execution`, `backend/app/persistence/graphs.py`, `backend/app/api/graphs.py`, `backend/app/main.py` and `backend/alembic/versions/0004_graphs.py`. Verification adds Phase 3 unit and integration tests, three development runners and versioned artifacts under `artifacts/phase3/v1`. The API and subsystem docs describe the implemented contracts. [API contract](GRAPH_API_CONTRACT.md) · [DAG engine](DAG_ENGINE.md) · [Scheduler](RESOURCE_SCHEDULER.md) · [Checksums (source reference)](PUBLIC_RELEASE.md#omitted-material)
