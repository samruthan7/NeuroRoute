# Escalation policy

The `conservative-v1` policy accepts verified answers, abstains when mandatory evidence is missing or unresolved, and treats graph execution failure separately. A provider length stop prevents acceptance.

For explicitly requested model-first arithmetic, the only eligible automatic action is correction through the registered exact symbolic adapter. A hard verification failure, unsupported output or truncated result can trigger one revision. The revision keeps completed analysis, replaces the generation branch with exact computation, then verifies the revised answer. The validated graph remains bounded by the original node cap and deadline. The attempt check includes both verifications and every pending correction node. Correction consumes no additional generation tokens. A ten-second minimum remaining-time rule is a conservative admission heuristic.

A revision cursor compare-and-swap and a previous-revision check protect the journal from duplicate revisions. The original expiry carries through recovery. The journal records requested and rejected escalations, the graph parent and retained nodes, verifier results and the final completed or abstained status.

Availability and budget constraints can still prevent correction. A separate deterministic structured repair action remains open.

## Atomic automatic transition

The runtime commits the request event and revision event in the same owner-scoped PostgreSQL transaction. It reserves adjacent cursors and checks the original cursor and graph state before writing. A committed cancellation prevents either event from being written. Tests exercised both commit orders, repeated cancel, cursor replay, retained node output, original expiry and a second owner's access. The coverage does not include cancellation of every active computation or process termination during an external model request.


## Larger-model retry for structured generation

An opt-in graph request with verify_answer, required_json_fields and a positive escalation_output_tokens reserves that many tokens from the existing max_output_tokens budget. The remainder caps revision 0, which is routed only to Qwen 1.5B. A truncated or structurally invalid result can trigger one revision to Qwen 7B. The selector checks the original attempt limit and deadline and reuses the existing routing admission with current residency and the reserved cap. Valid JSON with unverified meaning does not trigger a retry merely because it lacks semantic verification. Arithmetic continues to prefer its existing deterministic correction.

The revision retains analysis and prompt, replaces generation and reruns dependent formatting and verification. The atomic journal transaction records both the action and graph. Both verifications and both generation attempts share the original deadline. The two generation caps together never exceed the original output-token budget. A second failure produces abstention. Structural success leaves numerical reliability null and cannot establish semantic correctness.


## Same-document retrieval retry

A verified document graph can reserve retrieval_output_tokens from its original output budget. Revision 0 uses the remaining generation cap. Missing answer evidence, a neutral or contradictory NLI finding, or an unsupported quotation can request one additional search. Entailment alone remains inconclusive and does not request more evidence. Citation ownership or provenance failures are ineligible.

The revision retains analysis, the initial embedding, the initial retrieval and the selected prompt. MiniLM embeds a bounded query derived from the original question. The owner-scoped pgvector search excludes hashes already shown to the model. The executor also filters identical visible excerpts. The same generation model receives one distinct excerpt and the result reruns citation and claim verification. Exhaustion abstains before regeneration. Numerical reliability stays unset and semantic acceptance remains disabled.

Admission counts both checks plus all new nodes against the original attempt cap. The reserve caps regeneration and the original absolute deadline governs both revisions. The atomic journal and one-revision limit prevent another search after exhaustion. The time floor is an admission heuristic and the original deadline remains the enforcement boundary.


## Active graph cancellation

The owner cancellation transaction and the local dispatch gate share the graph controller lock. After the transaction commits, the controller signals the graph task before releasing that lock. The gate runs after reservation and immediately before local worker launch, pgvector search or Ollama request admission. Already-admitted work is outside that boundary. The revision transaction still checks owner, state and cursor independently, so a committed cancellation fences later revisions. Same-key submission returns the existing terminal graph.

The terminal SSE event is a backend outcome. A shielded Ollama request may still return after the graph is cancelled. The provider dispatch marker stays in place until that request drains. A request denied at the gate never starts HTTP and removes its marker. Local SymPy and NLI subprocess cleanup waits for kill and reap even if a second cancellation arrives.


## Interrupted verification

Recovery seals an interrupted verifier attempt as an execution failure. A recovered interruption or verifier deadline does not authorize a new automatic escalation. The rule also applies when the interruption finding was already committed before another restart. The authenticated-read recovery mechanism and original absolute deadline are preserved.

## Phase 4 restoration and evaluation

The paired panel exercised symbolic correction, larger-model retry and additional retrieval under their original budgets. Five revisions committed. The learned arm remained restricted by the existing authorization rule. [Action breakdown](../artifacts/phase4/paired-comparison-v1/metrics-extra.json)
