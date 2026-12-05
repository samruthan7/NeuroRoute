# Graph API contract

All endpoints require the existing bearer authorization. Graph and evidence reads are scoped to the authenticated owner.

| Method and path | Success |
| --- | --- |
| POST /api/v1/graphs/compile | 200 with the typed preview |
| POST /api/v1/graphs/execute | 202 with graph ID and status. Requires Idempotency-Key |
| GET /api/v1/graphs/{id} | 200 with status, definition and routing |
| GET /api/v1/graphs/{id}/nodes | 200 with node definitions and node events |
| GET /api/v1/graphs/{id}/telemetry | 200 with routing and measured event metadata |
| GET /api/v1/graphs/{id}/events | 200 with ordered SSE, replay after Last-Event-ID and completion at the terminal cursor |
| POST /api/v1/graphs/{id}/revisions | 202 with revision 1. Requires Idempotency-Key. Supports symbolic replacement or a second symbolic branch |
| POST /api/v1/graphs/{id}/cancel | 200 with the persisted current status |
| POST /api/v1/evidence | 201 with document ID, chunk count and embedding timing |
| GET /api/v1/evidence | 200 with owner-visible document IDs and source names |
| GET /api/v1/graphs | 200 with owner-visible graph IDs, statuses, families, creation timestamps and nullable routing policies |
| GET /api/v1/graphs/{id}/retrieval | 200 with recorded, owner-scoped retrieval batches and nullable cosine similarities |
| GET /api/v1/session | 200 with the authenticated workspace UUID |

Collection reads use `offset` (0–10,000, default 0) and `limit` (1–50, default 20). Graphs sort by descending creation time and ID. Sources sort by name and ID. Both collections use the existing owner-scoped database transaction and an explicit owner predicate.

Graph filters are combined with AND. `status` accepts queued, running, completed, failed, timed_out, cancelled and abstained. `policy` accepts capability, learned and fixed-strong and matches the recorded routing decision. A graph with no decision has a null policy. `created_from` is inclusive and `created_before` is exclusive. Both require timezone-aware timestamps and the lower bound must precede the upper bound. `task` is a trimmed 1–120 character, case-insensitive literal substring of the compiler's stored task text. The summary response omits the text. Direct component runs have a separate read path.

Retrieval returns `metric: "cosine_similarity"` and up to 24 ordered journal batches. Each has a sequence, node ID and chunks with document ID, chunk ID, source and nullable similarity. Scores are calculated as one minus the pgvector cosine distance of the actual query and chunk embeddings. Initial searches record up to three chunks, and a successful retry records its selected chunk. Historical events without scores return null. An owned graph with no retrieval records returns an empty list. The inspector read has no dispatch or journal recovery side effects.

Out-of-scope resources return 404. Invalid input returns 422. A reused submission key with different task data returns 409. Compilation and admission deadlines return 504. The service accepts task data and constructs the graph server-side.


The original definition remains in the snapshot. Revision definitions and retained node identities appear in `graph.revised` events. An authenticated graph read triggers recovery when the journal is active and the single dispatcher has no local job for it. SSE comments keep the connection active without consuming journal cursors.

## Phase 4 verification preview

Set `verify_answer` to request verification under the original graph budget. An optional `generate_arithmetic_candidate` flag is available for one explicit arithmetic calculation and enables a model-first candidate with one eligible exact correction.

`GET /api/v1/graphs/{id}/verification` returns owner-scoped status, verification and escalation history, revision records, and the final verification report when available. A completed report includes accepted output. An abstention reports findings and policy reasoning with empty outputs. Existing node telemetry remains available. The stream replays `verification.started`, `verification.completed`, `escalation.requested`, `escalation.rejected`, `graph.revised` and `graph.abstained` in journal sequence.

For a text-only graph, `required_json_fields` requests strict JSON object validation and checks up to eight named fields. It requires `verify_answer`. Well-formed output can still produce an inconclusive final decision.


### Opt-in larger-model retry

For verified text-only graphs with required_json_fields, escalation_output_tokens reserves tokens for one eligible Qwen 7B retry. Use an integer between 1 and 255 and below budget.max_output_tokens. The initial Qwen 1.5B cap is the total less the reserve. An ineligible reservation returns 422. The verification endpoint records the retry trigger, route admission, revision and final structural finding. Answers with only structural confirmation remain unverified.


### Opt-in retrieval retry

For a verified document graph, retrieval_output_tokens reserves a positive number of generation tokens below budget.max_output_tokens. The remaining tokens cap the first answer. The request must use an owned document and cannot combine this reserve with the larger-model reserve. The verification history records additional_retrieval and the inherited revision. The retry uses fresh MiniLM embeddings and the same document. Terminal abstention can include a no_additional_evidence node reason.

## Phase 4 restoration and evaluation

Graph requests can opt into the existing authorized learned routing mode with routing_mode=learned. The default is capability. The authorization check applies before compilation even for explicitly symbolic requests.
