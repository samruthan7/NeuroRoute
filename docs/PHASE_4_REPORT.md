# Phase 4 engineering report

Phase 4 remains incomplete. The capability router remains the default. The serving verifier uses a conservative evidence policy with nullable answer reliability. No database migration was required for the implemented scope. Verification, escalation and revision events use the existing graph journal and its forced row-level security.

## Architecture and verification inventory

The graph API supports opt-in verification. Registered checks cover bounded exact arithmetic, citation provenance and quotation matching, and CPU NLI over short claims. Arithmetic verifies a zero residual using the isolated SymPy adapter. The live path relies on typed expressions supplied by the request. Generated output is data and can never select executable code. A separate opt-in structured contract validates JSON objects, rejects duplicate keys and nonfinite numbers, and checks required fields. Structural validity leaves semantic correctness unresolved. General algebra, equation solutions, units and structured repair remain open.

Evidence verification checks the selected owner-scoped chunk metadata and content digest. It verifies quoted spans against the actual prompt excerpt. The NLI worker classifies up to four claim spans against the selected excerpt. The implementation persists offsets, chunk references, labels and model scores. It reports NLI contradiction signals and leaves semantic entailment inconclusive under the current acceptance policy. Retrieval remains limited to the existing document graph and its selected chunk.

## NLI measurements

The host reported an AMD Ryzen 7 7445HS with six cores and twelve logical processors, and an RTX 3050 Laptop GPU with 6,144 MiB VRAM. The pinned Apache-2.0 DeBERTa AVX2 QUInt8 export ran with ONNX Runtime 1.21.0 and Tokenizers 0.21.1 on Windows using CPUExecutionProvider. All three controlled entailment, neutral and contradiction labels matched the configuration and expected cases. For a batch of three, session initialization was 1,462 ms, first inference 30.4 ms, and five warm inferences ranged from 18.9 to 23.6 ms. Process working set was 35.4 MiB before initialization and 283.0 MiB after inference. These are point measurements. The production verification path starts one isolated process per call. Controlled single-claim runs through the subprocess took about 1.64 to 1.76 seconds. [CPU probe](../artifacts/phase4/v1/nli-cpu-probe.json) · [Publisher model card](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall)

## Development dataset and reliability

Offline replay used 238 completed Qwen answers from 120 development tasks across 24 families. Two Qwen outcomes without answers were excluded from this conditional reliability task. The dataset checksum and grouped metrics reproduced on rerun. The arithmetic verifier found 9 verified, 20 contradicted and 1 unsupported answers. It was inapplicable for 208. The dataset separates source identity and correctness labels from the four model inputs. [Dataset card](VERIFICATION_DATASET_CARD.md) · [Feature schema](POST_EXECUTION_CONFIDENCE.md)

| Grouped challenger | Accuracy | Balanced accuracy | Brier score | Log loss |
| --- | ---: | ---: | ---: | ---: |
| Fold empirical correctness | 66.81% | 50.00% | 0.2266 | 0.6466 |
| Logistic regression | 64.29% | 50.34% | 0.2346 | 0.6557 |
| Random forest | 66.81% | 50.32% | 0.2183 | 0.6253 |
| Gradient boosting | 67.65% | 56.04% | 0.1990 | 0.5788 |

The transparent policy accepted nine answers and all nine were correct under the recorded rubric. Its coverage was 3.78%. It abstained on 70 correct and 159 incorrect answers. This narrow arithmetic subset gives limited support for comparisons with learned challengers at their 0.5 research threshold. Raw grouped calibration bins are available. No learned estimator was promoted, no post-hoc calibration was selected and no serving threshold or probability was fitted. Historical fixed-route context covers 120 paired tasks. Qwen 1.5B got 35 correct and Qwen 7B got 44 correct, with one execution failure each. The paired family-level accuracy difference of 7.5 percentage points has a bootstrap interval of −0.8 to +15.8 points across 24 families. Historical latency and token details are available as observational context. A paired live fixed-model, capability, verification and learned-routing policy panel remains open. [Grouped metrics](../artifacts/phase4/v1/reliability-comparison.json)

## Policy, telemetry and persistence

The conservative policy accepts eligible exact results, reports unsupported or inconclusive checks, and can request one exact correction for an explicitly enabled model-first arithmetic run. The controller checks the original deadline and aggregate attempt budget, preserves the completed analysis output and uses an owner-scoped journal cursor to persist the revision. The correction branch uses no additional model tokens. Ten seconds of remaining wall-clock time is a fixed admission allowance. There is no comparative evidence for this heuristic or a multi-objective selector. [Escalation policy](ESCALATION_POLICY.md)

The live arithmetic candidate failed the bounded numeric grammar. This triggered one persisted correction, from revision 0 to 1 at journal sequence 19, retaining `analysis`. The corrected exact result was `99051080/143`. The revised verifier took 394.5 ms and returned a zero residual. The revised graph ran in 6.81 seconds including journaling and scheduling. The 1.5B model used 79 input and 11 output tokens. Its formatted final response contained the number 8000. An independent rational comparison after the run confirmed that 8000 differs from the exact result. The live trigger was the unsupported output form. [Durable arithmetic trace (source reference)](PUBLIC_RELEASE.md#omitted-material)

Live preliminary checks accepted `Exact result: 1/2` and abstained on an unsupported symbolic result. The measured check times were 393 ms and below 1 ms, respectively. The verification endpoint returned 404 for the other owner. SSE replay resumed after the supplied start cursor. An end-to-end evidence graph used real MiniLM, owner-scoped retrieval, Qwen and the pinned NLI worker. The worker linked a claim span to the selected chunk, recorded entailment in 1.55 seconds and abstained under the conservative policy. The initial evidence fixture failed when the Windows selector loop could not launch an asyncio subprocess. The fix uses the isolated process pattern shared with SymPy. The real selector-loop test and repeated evidence fixture passed. [Evidence retest (source reference)](PUBLIC_RELEASE.md#omitted-material)

A separate live arithmetic fixture allowed five total attempts. It exhausted that allowance on the original graph and verification. The controller recorded one escalation rejection, returned empty outputs and persisted no graph revision. Both fixture verification endpoints returned 404 to the second owner. [Original fixture outcomes (source reference)](PUBLIC_RELEASE.md#omitted-material)

Unit tests demonstrated reuse of a completed verifier result on recovery and abstention when a verifier was interrupted. Live cancellation, restart and revision conflict coverage specific to Phase 4 remains open.

## Development scenario coverage

| Requested scenario | Evidence |
| --- | --- |
| Correct math accepted | Live verified fraction and isolated residual tests. |
| Incorrect math detected | Real residual tests return contradicted. The live model's formatted number was independently compared with the exact result. |
| Incorrect math corrected | Real Qwen output replaced through a persisted symbolic revision. |
| Small-to-large model escalation | Open. |
| Unsupported factual claim | Controlled neutral NLI fixture and conservative evidence abstention. |
| Contradictory evidence | Real NLI contradiction fixture. |
| Invalid citations | Required-citation, wrong-document and quote-mismatch checks. |
| Additional retrieval for missing evidence | Open. |
| Malformed structured output | Direct JSON verifier tests. |
| Inconclusive verification | Live NLI entailment finding and conservative abstention. |
| Insufficient remaining budget | Live five-attempt graph abstained and persisted a rejection. |
| Maximum revision enforcement | One revision in the live correction. Dedicated conflict fixtures remain open. |
| Repeated unsuccessful actions | Static revision and action bounds. Dedicated repeat fixture remains open. |
| Verification timeout | Bounded deadlines are implemented. Dedicated verification timeout fixture remains open. |
| Verifier failure | Deterministic worker-failure injection returned execution failure. |
| Cancellation during verification | Existing cancellation regression passed. A dedicated verification pause fixture remains open. |
| Restart during escalation | Focused tests recover a completed verification or mark an interrupted check. Live restart during automatic revision remains open. |
| Cross-owner rejection | Actual API checks returned 404 for verification, evidence and budget fixtures. |

## Acceptance gates

| Gate | Status |
| --- | --- |
| 1 · Typed modular verification | Implemented for the registered arithmetic, evidence and NLI paths. |
| 2 · Real deterministic verification | Demonstrated with the isolated SymPy worker, including equivalent and incorrect fractions. |
| 3 · Evidence and citation verification | Provenance and quote fixtures passed. A live owner-scoped evidence graph produced a real NLI claim finding. |
| 4 · Real NLI inference | Passed the controlled CPU probe with three matching labels and recorded memory and latency. |
| 5 · Versioned features and leakage checks | Implemented for the current attempt and checked against the historical development data scope. |
| 6 · Reproducible verification dataset | Passed a repeated checksum and grouped metrics comparison. Coverage is mainly arithmetic. |
| 7 · Reliability estimator comparison | Empirical, logistic, forest and boosting compared. Conservative policy retained. |
| 8 · Confidence provenance | Serving reliability remains null. NLI scores are labeled relation signals. |
| 9 · Automatic graph revision | Passed the live arithmetic correction with one persisted revision and retained analysis. |
| 10 · Real incorrect answer corrected | Passed. The persisted live 1.5B candidate contained the wrong final number 8000. One symbolic revision verified 99051080/143. |
| 11 · Insufficient-budget abstention | The live five-attempt fixture rejected revision and abstained with empty outputs. |
| 12 · Loop bounds | One revision enforced by the graph shape and journal. Live repeat and conflict cases remain pending. |
| 13 · Original budget | Deadline and attempt budget carried through the loop. No additional generated tokens for correction. |
| 14 · Durable decisions | Verification and revision use the existing graph journal. |
| 15 · SSE ordering and replay | Live acceptance and abstention replay checked. |
| 16 · Cancellation and recovery | Verifier recovery covered by focused tests. Full interrupted-revision and cancellation panel remains open. |
| 17 · Two-owner isolation | Live verification endpoint returned 404 for the second owner. Full adversarial concurrency coverage remains open. |
| 18 · Regression | 106 passed, 0 failed, 0 skipped with all live flags enabled. |
| 19 · Development policy comparison | Grouped offline metrics complete. Paired live policy comparison remains open. |
| 20 · Held-out protection | No held-out tasks or labels opened or executed for Phase 4. Git diff confirms that the frozen dataset files are unchanged. |

## Modified files and artifacts

- Graph API, compiler, DAG validation, executor and journal persistence under `backend/app`.
- Verification and NLI components under `backend/app/execution`.
- Focused and live tests under `backend/tests`.
- Reliability replay and NLI probe under `ml/evaluate`.
- Optional pinned NLI libraries in `pyproject.toml` and `uv.lock`.
- Development dataset, grouped metrics, NLI probe and checksums under `artifacts/phase4/v1`.
- Phase 4 architecture, policy, feature and dataset documentation plus project status, architecture, graph API contract and traceability under `docs`.


## Regression and tooling

The final regression ran with the documented local API, Ollama, PostgreSQL and the locked NLI extra. All three live-test flags were enabled. It reported 106 passed, zero failed and zero skipped in 280.10 s, with six existing scikit-learn optimizer warnings. The earlier live attempt without the API reported 76 passes and 11 failures. The next correction regression exposed a symbolic output literal-limit bug, with 93 passes and one failure. The bounded literal rewrite and exact-output test resolved it. Ruff lint, Ruff format, the dependency lock check and Git whitespace validation passed. Windows Application Control blocked mypy's native module. No database schema or grant changes were applied.

### Reproduction

With the local API and authorized development service credentials available, enable the three live flags and run the suite from the authorized checkout.

```powershell
$env:NEUROROUTE_LIVE_TESTS = '1'
$env:NEUROROUTE_PHASE3_LIVE_TESTS = '1'
$env:NEUROROUTE_PHASE4_LIVE_TESTS = '1'
uv run --locked --extra nli pytest -q
```

A fresh checkout needs the three hash-verified NLI files described in the verification architecture to run evidence inference. The open gates require a broader development-only escalation panel, stronger deterministic coverage, evidence regeneration and a paired policy comparison.

## Continuation results

Replaying the 238 completed answers reproduced 9 correct acceptances, 70 correct rejections and 159 incorrect rejections. The 208 answers with unavailable verification included every rubric-correct rejection. The original policy rejected 20 proven contradictions and one unresolved answer. Escalation feasibility at the historical decision point is unrecorded. The audit retains every answer hash, source run ID, rubric judgment, applicable and missing signals, and decision reason. [Per-answer audit](../artifacts/phase4/v2/rejection-audit.json)

The production verifier gained exact whole-answer integer and fraction normalization. The offline comparison used identical answer hashes and rubric labels. Both versions verified 9 of 238 answers, all nine correct. The experiment found no coverage gain. The grouped empirical, logistic regression, random forest and gradient boosting risk–coverage curves retained the conservative policy. The best observed challenger at 30% or greater coverage achieved 53.6% accepted-answer accuracy at 46.2% coverage. The target of at least 90% accuracy at 30% coverage remains unestablished. Numerical reliability remains unset. [Coverage and risk–coverage results](../artifacts/phase4/v2/exact-presentation-coverage.json)

The checksum-pinned CPU model evaluated 15 synthetic premise–claim cases across five disjoint families. Nine cases were reserved for the synthetic evaluation partition. At threshold 0.95 the evaluation partition had one false entailment and one false contradiction. At 0.99 it had zero observed false positives, with only two entailments accepted and one contradiction detected. Each evaluation class had three examples. The panel is too small to support a serving threshold. The pair-level conflicting-bulletin probes do not validate multi-chunk aggregation. [NLI threshold results](../artifacts/phase4/v2/nli-threshold-analysis.json)

The request event and automatic revision now commit in a single owner-scoped PostgreSQL transaction. Two restricted-runtime fixtures passed with cancellation and revision committed in opposite orders. They verified adjacent cursors, terminal persistence, cancellation idempotency, no post-cancel node start, retained analysis, original expiry on replay and rejection of the second owner. These fixtures exercise committed boundaries rather than terminate the backend process. The initial direct database fixture failed under the Windows Proactor loop and exposed the runtime credential in its traceback. The corrected fixture uses the production selector loop and sanitizes database errors. Rotate the exposed runtime credential. No schema or grant changes were applied.

### Continuation gate inventory

| Gate | Status and remaining evidence |
| --- | --- |
| 1 | Passed for registered verifiers. Architecture and focused contracts remain the source of scope. |
| 2 | Passed for exact numeric verification. Broader symbolic equivalence and equation substitution remain open. |
| 3 | Passed for prior live provenance and claim verification. Additional retrieval and multi-chunk policies remain open. |
| 4 | Passed for real CPU inference. The continuation panel does not justify a semantic acceptance threshold. |
| 5 | Passed for the original grouped post-execution features and leakage checks. |
| 6 | Passed for the original development replay. The per-answer continuation audit and coverage artifact are reproducible. |
| 7 | Passed for challenger evaluation and conservative selection. Calibration and promotion lack sufficient evidence. |
| 8 | Passed. Numerical reliability remains null. |
| 9 | Passed for arithmetic revision. Larger-model and retrieval revision actions remain open. |
| 10 | Passed by the original real incorrect arithmetic correction. |
| 11 | Passed by the original live budget abstention. |
| 12 | Partial. The restricted commit-order treatment prevents duplicate automatic revisions. The broader action loop panel remains open. |
| 13 | Passed for existing arithmetic correction. New model and retrieval work would require a shared budget across attempts. |
| 14 | Passed for durable arithmetic decisions. Request and revision now share one transaction. |
| 15 | Passed for prior SSE replay and adjacent committed request/revision cursors. |
| 16 | Partial. Commit-order and checkpoint tests passed. Active verification cancellation and real restart during escalation need further evidence. |
| 17 | Passed for previously exposed resources and the restricted journal fixture. Future escalation actions will need new owner-isolation checks. |
| 18 | Continuation live suite passed 113 tests. Two newly added persistence scenarios passed separately. |
| 19 | Partial. Grouped offline evaluation and risk–coverage are complete for the recorded cohort. The paired live policy comparison remains open. |
| 20 | Preserved. The continuation replay reads the fixed development paths and a separate constructed panel. |

Reproduce from the authorized checkout:

~~~powershell
uv run --locked --extra nli python -m ml.evaluate.phase4_rejection_audit
uv run --locked --extra nli python -m ml.evaluate.phase4_nli_thresholds
uv run --locked --extra nli python -m ml.evaluate.phase4_coverage
~~~

Continuation code is in the existing verification engine, graph API and graph store, and the new evaluation modules under the project evaluator. The tests extend the Phase 4 unit and integration files. New artifacts are isolated in the [version 2 checksum manifest (source reference)](PUBLIC_RELEASE.md#omitted-material). The historical version 1 evidence is preserved.

### Continuation regression

The complete live regression collected before the new direct PostgreSQL fixtures reported 113 passed, zero failed and zero skipped in 265.74 seconds, with six existing scikit-learn optimizer warnings. The live arithmetic fixture produced one correction, and the final verifier took 355.3 ms. After the selector-loop fix, the two new direct PostgreSQL scenarios both passed in 18.94 seconds, with two unrelated tests deselected by the filter. The earlier direct fixture run failed both cases due to the incompatible test event loop. Ruff lint, formatting, and the dependency-lock check passed. Windows Application Control continued to block mypy. Byte-for-byte replay reproduced all three new artifacts and validated the original checksums.

No commit or Phase 5 work was performed. The tracked frozen dataset files match their original revision. The continuation did not open held-out labels or execute held-out tasks.


## Automatic larger-model escalation

The previous controller only admitted arithmetic revisions. Initial graph compilation also gave the first model the full output-token allowance. This change introduces an explicit reserve within the original budget and a structured-answer retry when Qwen 1.5B truncates or violates the required JSON contract. The retry uses the existing capability admission for Qwen 7B with current residency and a deadline bounded by the original one. It retains completed analysis and prompt. Revision 1 is terminal with respect to automatic escalation. The semantic acceptance policy and numerical reliability remain unchanged.

The three [predefined development fixtures](../artifacts/phase4/larger-model-v1/panel.json) were run once in order with real Ollama and PostgreSQL. The small initial cap intentionally exercised truncation. The first case reserved 112 tokens for the retry. The second reserved 16 to test an unsuccessful retry. The third had a five-attempt limit to test rejection. These are controller tests and the unequal reserves do not establish a model-quality advantage.

| Fixture | Initial verification | Retry verification | Generated tokens | Client wall time |
| --- | --- | --- | ---: | ---: |
| Structured retry | Truncated, invalid JSON | Valid JSON with required fields, meaning unverified | 16 + 42 of 128 | 54.11 s |
| Retry still truncated | Truncated, invalid JSON | Truncated, invalid JSON | 16 + 16 of 32 | 43.00 s |
| Attempt-budget denial | Truncated, invalid JSON | Rejected before 7B dispatch, remaining attempt budget | 16 of 128 | 23.03 s |

Both retry cases switched from a resident Qwen 1.5B to a resident Qwen 7B. The 7B generation nodes took 16.11 s and 12.96 s. Ollama reported 12.31 s and 10.76 s of model load, respectively. Provider load captures observed switching overhead and does not separately time eviction. The route estimated 11.31 s in both cases. Prompt token counts were 101 per attempt in the first case and 98 per attempt in the second. The denied case used 96 prompt tokens. Structured verification itself stayed below 0.12 ms per check. Client wall time includes admission, scheduling, journaling and polling.

Read-only inspection of the durable journal confirmed contiguous cursors and adjacent escalation-request and revision events. Both successful commits retained analysis and prompt without rerunning them. Both revisions used the original budget, started all work before the stored expiry and reached a terminal state before it. Each used eight out of twelve attempts. The denial used five out of five and wrote no revision. A second owner could see neither journal. No migrations or privilege changes were made. The full initial and retry answers, verifier results and telemetry are in the [raw live trace (source reference)](PUBLIC_RELEASE.md#omitted-material) and [verified summary](../artifacts/phase4/larger-model-v1/verified-summary.json). [Checksums (source reference)](PUBLIC_RELEASE.md#omitted-material)

| Relevant original gate | Evidence from this change |
| --- | --- |
| 9 · Automatic graph revision | Real 1.5B-to-7B transition demonstrated twice. Previous arithmetic evidence preserved. |
| 10 · Real incorrect answer corrected | Previous arithmetic gate remains passed. The new corrected case establishes structural repair only. |
| 11 · Insufficient budget | Real five-attempt case abstained without dispatching 7B. |
| 12 · Loop bounds | An unsuccessful 7B retry produced a single revision and no repeat. |
| 13 · Original budget | Original attempt, output-token and expiry limits verified against persisted events. |
| 14 and 15 · Durable decisions and order | Both commits preserved adjacent request/revision cursors and the inherited graph lineage. |
| 16 · Lifecycle recovery | Existing recovery and cancellation coverage is unchanged. The broader Phase 4 fault panel remains open. |
| 17 · Owner isolation | Both verification API and journal checks denied the other owner. |
| 19 and 20 · Evaluation and isolation | The paired development policy comparison remains open. The three fixtures were independent of the frozen dataset. |

Only the larger-model action was added. Retrieval escalation, balanced mode, further training and Phase 5 remain outside this change.


Six new selector regressions cover a repaired structure, an unsuccessful retry, attempt-budget denial, unavailable 7B, no retry for already-valid structure and invalid reservations. The unit suite passed 110 tests with zero failures and zero skips. Ruff lint, formatting and dependency-lock checks passed. The live panel ran separately. Prior artifact checksums matched and the held-out dataset tree was unchanged. The working tree remains uncommitted.


## Automatic retrieval escalation

The initial evidence graph exposed only its highest-ranked excerpt to the generator. The selector had no retrieval action and compilation assigned the full output allowance to the first generation. The opt-in retrieval reserve now funds one document-local retry. When the verifier sees missing answer evidence, unresolved or contradictory support, or an unsupported quotation, the controller can commit an additional retrieval request and revision together.

The revision retained analysis, the first embedding, initial retrieval and initial prompt. It embedded a bounded reformulation of the original question with MiniLM, searched the same owner-scoped document in pgvector and filtered hashes and identical visible excerpts already provided to the model. It reused the same generation component for any regenerated output. The combined attempt cap includes both possible verification steps. The semantic policy and null numerical reliability are unchanged.

The [frozen development panel](../artifacts/phase4/retrieval-v1/panel.json) contains three synthetic documents or document variants independent of the held-out benchmark. The initial technical attempt was interrupted after discovering a DAG fan-out violation. The fix also checks whether the revised shape can fit within the original attempt limit before validating it. The unchanged panel was then executed against the corrected controller. The first budget fixture's SSE connection closed before its initial generation finished. Its committed prefix was read back without dispatching work and retained alongside the retest of that same fixture. [Interrupted budget journal (source reference)](PUBLIC_RELEASE.md#omitted-material)

| Fixture | Observed outcome | Client wall time | Generated tokens |
| --- | --- | ---: | ---: |
| Additional support | Initial answer reported missing evidence. The retry exposed a different excerpt, generated COBALT FINCH, and received an entailment signal. The graph abstained. | 54.77 s | 7 + 6 |
| Duplicate evidence only | The retry embedded the reformulated query. The search exhausted distinct evidence and abstained before regeneration. | 43.59 s | 7 |
| Attempt budget denial | Seven attempts consumed the original allowance. The controller rejected retrieval escalation without dispatching a second embedding. | 33.20 s | 7 |

The successful search used 8.65 s in its retry embedding node, including 7.61 s of provider load, and 2.06 s in its search and excerpt construction node. Qwen 1.5B was resident before retry embedding and absent afterward. The regenerated answer took 3.84 s at the generation node, including 2.93 s of Qwen loading. The duplicate-only case took 5.82 s in retry embedding and 1.44 s in search. MiniLM evicted Qwen in that run too. The provider telemetry does not isolate eviction time from loading. Full initial and retry measurements and claim-to-excerpt findings remain in the raw traces.


The sealed journals showed one revision for each of the successful and exhausted retrieval cases, and none for budget denial. The durable request and revision cursors were adjacent. All retained nodes ran once. The fixtures consumed 12, 9 and 7 attempts, respectively. All completed before their original stored deadlines. The API denied the other owner at document compilation and on graph, node, verification and SSE reads. The PostgreSQL owner and document constraints remained in effect.

| Relevant gate | Retrieval evidence |
| --- | --- |
| 3 · Evidence and citation verification | The fresh excerpt led to an NLI entailment signal tied to the cited chunk. |
| 9 · Automatic graph revision | Both permitted retries persisted revisions through the existing atomic journal. |
| 11 · Insufficient budget | The live seven-attempt fixture rejected a retry and abstained. |
| 12 and 13 · Loop and budget bounds | Duplicate excerpts exhausted the retry. All cases stayed within attempt, revision, verification, output-token and expiry limits. |
| 14 and 15 · Durability and ordering | Adjacent committed cursors and retained nodes were checked from persisted SSE. |
| 17 · Owner isolation | Two-owner fixtures denied all tested foreign document and graph reads. |
| 19 and 20 · Evaluation scope | The broader paired policy comparison remains open. The retrieval fixtures used only synthetic development documents. |

Full evidence is in the [original live record (source reference)](PUBLIC_RELEASE.md#omitted-material), [budget retest (source reference)](PUBLIC_RELEASE.md#omitted-material), [verified summary](../artifacts/phase4/retrieval-v1/verified-summary.json), and [checksum manifest (source reference)](PUBLIC_RELEASE.md#omitted-material). Retrieval scope is one alternative excerpt within the same document. Broader lifecycle recovery and the live policy comparison remain outside this change.

Four new unit regressions cover retained ancestors and token reservation, duplicate and distinct excerpts, and budget rejection before dispatch. The full unit suite reported 114 passed, zero failed and zero skipped. Ruff and the dependency lock check passed. Previous evidence manifests still match. No credentials, database schema or grants changed. The held-out dataset tree is unchanged and the working tree remains uncommitted.


## Active cancellation

A node start event previously preceded its resource reservation, and the Ollama wrapper could spend time on provider preparation after the start event. The controller now serializes actual dispatch admission with the owner cancellation transaction and local cancellation signal. The fence is checked before local subprocess launch, before pgvector search, and in the shielded Ollama task before HTTP. Committed cancellation continues to fence new revisions at the existing PostgreSQL compare-and-swap. No schema, credential or grant changes were needed.

The first live pass exposed a cleanup bug when a verifier timeout and owner cancellation overlapped during subprocess launch. The shared worker runner now waits for kill and reap across repeated cancellation. A deterministic regression covers that exact timing window. The first live pass also encountered an active retrieval fixture timeout and two restricted database connection failures. The initial traces were preserved. The active fixture retest extends the observation window and uses the same production deadline logic.

Live fixtures exercise cancellation during the launched SymPy and NLI worker stages, route selection before a revision, an active larger-model attempt, and active retrieval after revision. The first two launch real local subprocesses with a controlled launch barrier and verify process exit. The pending and retrieval stages use deterministic barriers. A separate fixture sends a real Qwen 7B request through Ollama with PostgreSQL and the controller active. The original captured provider response arrived after owner cancellation returned. The detached response drained successfully and external termination remained unconfirmed.

The [active journal traces](../artifacts/phase4/cancellation-v1/) show terminal transitions and SSE replay cursors without exposing credentials or private output. Completed nodes and findings remain in the journal. A second owner receives 404, repeated cancellation emits one terminal event, and same-key submission returns the cancelled graph without creating or retrying work. Recorded revisions preserve original budgets and inherited expiry. The five active scenario checks passed and close the active-cancellation portion of gate 16. Restart recovery during escalation remains open. This work also supplies cancellation-specific evidence for gates 12 through 15 and 17. It does not advance the paired policy comparison.


| Active cancellation scenario | Verified outcome |
| --- | --- |
| Deterministic verification | The second real SymPy worker was launched and then reaped. The prior symbolic computation remained in the journal. |
| NLI verification | The real NLI subprocess was launched and then reaped. The completed generation and citation nodes remained. |
| Pending escalation | The original verification finding remained. There was no automatic revision. |
| Active 7B escalation | The existing revision and verification finding remained. The real provider request drained after backend cancellation in the first live 7B trace. |
| Active retrieval escalation | The initial finding and completed retry embedding remained. A deterministic barrier held the retrieval operation and cancellation prevented regeneration. |

The corrected live run reported 9 passed, zero failed and two deselected, including three restricted PostgreSQL cases for cancellation-first, revision-first and simultaneous commits. The earlier live run reported three passed and four failed. Its failed scenarios are preserved in the summary and the report. The final focused unit run covered both cancellation and deadline rejection at the provider gate. [Verified summary](../artifacts/phase4/cancellation-v1/summary.json) · [Live final trace (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Cold 7B trace (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Checksums (source reference)](PUBLIC_RELEASE.md#omitted-material)

The final unit suite passed 118 tests with zero failures and zero skips. Ruff lint, Ruff formatting and the lock check passed. The frozen dataset tree is unchanged. The original experimental checksums still match and the working tree remains uncommitted.


## Restart recovery work in progress

**Gate 16 remains partial.** Its active-cancellation portion passed previously. Authenticated-read recovery already reconstructs the latest committed graph, retains completed outputs and uses the persisted absolute expiry. A verifier interruption or deadline finding now prevents a new automatic escalation. A focused test exercises both the initial interrupted check and a second replay of its committed finding.

The recovery panel defines all six requested boundaries. It uses a separate gated backend process for scenario A, a rollback injection for B, and restricted PostgreSQL journal prefixes for C through F. The live gate remains blocked. The restricted role authenticated in isolated TLS and owner probes. During the panel, database connections failed intermittently in authentication, fixture seeding and journal reads. One backend lookup failed and another attempt timed out before the verifier-start event could be observed. The preserved prefix shows committed computational nodes, but no verified completion of the active-verification restart. There are no completed live A–F scenario results to report. [Recovery status](../artifacts/phase4/recovery-v1/attempt-status.json) · [Interrupted prefix (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Checksums (source reference)](PUBLIC_RELEASE.md#omitted-material)

The paired live policy comparison and final consolidated live regression remain pending under the required sequencing. Phase 4 remains incomplete and Phase 5 remains gated. No schema, credentials, grants, learned routing authorization or acceptance thresholds changed. No held-out tasks were opened or executed for this work.

Recovery-stage checks passed 119 offline unit tests with zero failures and zero skips in 26.17 seconds. Ruff lint, formatting, and dependency-lock checks passed. The consolidated live result remains pending.


## Session Pooler restoration and final development evaluation

Phase 4 remains incomplete. The learned arm of the requested paired comparison requires an already-authorized development principal. No authorization grant was changed.

The updated runtime Settings accepts a project-qualified restricted login only at the Supabase Session Pooler on port 5432. The running backend used the updated runtime file and no process-level override was present. Sync and Windows selector-loop async transactions succeeded. Client-to-pooler TLS was observed. The PostgreSQL-side probe reported no TLS on the pooler-to-database leg. Hostname verification and the migration connection remain unchanged. All seven forced-RLS table checks, concurrent owner isolation, transaction-local owner context reset and restricted grants passed. Three PostgreSQL race tests passed. [Compatibility checks (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Final security and readiness](../artifacts/phase4/final-review-v1/security-and-readiness.json)

### Restart recovery

| Scenario | Observed terminal result and evidence |
| --- | --- |
| A · Active verification | A real backend process was terminated after the gated verifier started. Authenticated-read recovery retained the completed nodes and recorded interrupted verification before abstaining. |
| B · Escalation decision persistence | An injected failure rolled back the restricted PostgreSQL revision transaction. Recovery saw no partial action and abstained within the five-attempt budget. |
| C · Atomic revision | The committed escalation and adjacent revision events survived. The completed generation checkpoint was reused and structural verification abstained. |
| D · Active larger-model crash prefix | The interrupted 7B node was marked uncertain. Recovery preserved completed work and did not redispatch the node. The graph failed conservatively. |
| E · Active retrieval crash prefix | The interrupted retry embedding was marked uncertain. Initial evidence remained in the journal and no further retrieval or regeneration was dispatched. The graph failed conservatively. |
| F · Final answer persistence | Pending verified acceptance resumed without repeating verification. The committed control remained terminal. |

The original expiry, node and verifier attempts, retained outputs, owner boundary, ordered SSE and same-key submission were checked. B through F use deterministic database crash prefixes or rollback injection. Scenario A uses a real backend process interruption with a gated verifier. [Recovery summary](../artifacts/phase4/recovery-v1/passed-summary.json)

### Paired development results

The frozen panel included ten original development tasks and two constructed fixtures. The order rotated by task. Each policy used the same task content and original 120-second and 64-output-token budget, with policy-specific packaging for documents and typed arithmetic. The residency methodology used serialized natural execution without forced eviction. Document ingestion telemetry is reported separately. Read-only polling retried transport failures. The runner did not resubmit failed generation cases. All 48 eligible rows and all twelve ineligible slots referencing the authorization probe are retained.

| Policy | Correct / 12 | Abstained | Mean / median / p95 s | Prompt / output tokens | Strong calls |
| --- | ---: | ---: | --- | ---: | ---: |
| Fixed Qwen 1.5B | 3 | 0 | 4.86 / 2.43 / 17.55 | 1079 / 129 | 0 |
| Fixed Qwen 7B | 2 | 0 | 10.67 / 11.44 / 15.77 | 1079 / 175 | 12 |
| Capability | 5 | 0 | 9.97 / 10.88 / 15.14 | 957 / 133 | 0 |
| Capability + verification | 2 | 10 | 14.87 / 9.52 / 32.03 | 1352 / 130 | 1 |
| Learned + verification | Ineligible | — | — | — | — |

Policy D accepted two correct answers, giving 16.7% verified coverage and 100% observed accuracy among those two. Its overall correct-answer rate was 16.7%, with ten abstentions. The offline rubric identified four correct rejected candidates. Five escalations committed, including three retrieval retries, one symbolic correction and one larger-model retry. One escalation improved an accepted answer and two improved the offline candidate score. The structural fixture produced no successful structural repair in this panel. Three escalations remained unsuccessful by the recorded policy signals. No budget violation was observed in the measured attempts.

Against fixed 7B, the paired correctness differences were +8.3 percentage points for A, +25.0 for C and 0 for D. D averaged 4.19 seconds longer, with one strong-model call versus twelve. Its observed warm and switching provider load averages were 0.01 and 4.91 seconds. These are descriptive results from a small repeated development panel. The task-level bootstrap and maximum-as-p95 carry that limitation. Node wall time, loading and verification are reported separately to avoid double counting overlapping timings. [Raw results (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Scored CSV](../artifacts/phase4/paired-comparison-v1/scored.csv) · [Paired metrics](../artifacts/phase4/paired-comparison-v1/metrics.json) · [Escalation and residency](../artifacts/phase4/paired-comparison-v1/metrics-extra.json)

### Final acceptance review

| Gate | Original requirement | Status | Evidence | Limit |
| --- | --- | --- | --- | --- |
| 1 | Typed modular verification engine | Pass | Versioned findings and policy decisions. Arithmetic, JSON and evidence contracts are exercised by unit and live tests. | General answers may lack a usable contract. |
| 2 | Real deterministic verification | Pass | Isolated SymPy and live correction in v1; exact-format and interruption regressions. | Support is limited to the audited grammar. |
| 3 | Evidence and citation verification | Pass | Live provenance checks, NLI and retrieval revision in retrieval-v1. | Source support cannot establish factual truth. |
| 4 | Real NLI inference | Pass | Pinned CPU ONNX probe and controlled threshold panel in v1 and v2. | No serving semantic threshold selected. |
| 5 | Versioned, leakage-audited post-execution features | Pass | Post-execution schema, family-disjoint grouped fit and replay in v1 and v2. | Available evidence differs by task. |
| 6 | Reproducible development verification dataset | Pass | Original cohort checksums and deterministic v2 replay. | Arithmetic dominates verified labels. |
| 7 | Reliability candidates evaluated with justified selection | Pass | Empirical, logistic, forest and boosting comparisons plus risk–coverage analyses in v1/v2. | No justified numeric serving estimator. |
| 8 | Confidence representations avoid guarantees | Pass | Serving numerical reliability remains null. NLI relation scores remain claim signals. | Semantic acceptance remains disabled. |
| 9 | Verification-driven graph revision | Pass | Real symbolic, larger-model and retrieval traces in v1, larger-model-v1 and retrieval-v1. | One revision per graph. |
| 10 | Real incorrect answer corrected | Pass | Real Qwen arithmetic correction in v1 and a correct accepted improvement in the paired panel. | JSON structure alone is insufficient. |
| 11 | Insufficient-budget abstention | Pass | Real attempt-cap denials in larger-model-v1 and retrieval-v1. | The paired panel had no budget denial. |
| 12 | Strict loop bounds | Pass | Unit limit checks and persistent single-revision evidence in both escalation panels. | Recovery treats uncertain work conservatively. |
| 13 | Original budget charged | Pass | Executor limits, measured caps and paired audit of attempted work. | Actual token totals depend on observed provider counters. |
| 14 | Durable verification and escalation decisions | Pass | Restricted PostgreSQL atomicity and recovery B/C/F. | No exactly-once external computation claim. |
| 15 | SSE event ordering and replay | Pass | Contiguous cursors and post-restart SSE checks in recovery-v1 and cancellation-v1. | Existing authenticated-read trigger retained. |
| 16 | Cancellation and recovery | Pass for tested boundaries | Five active cancellation stages, real gated backend termination in A and restricted crash-prefix scenarios B–F. | D/E simulate the interrupted provider boundary. External termination remains unconfirmed. |
| 17 | Two-owner isolation | Pass | Forced RLS, session-local tests and cross-owner denials in recovery and cancellation. | Only approved development identities audited. |
| 18 | Existing phase regressions | Pass | The final consolidated live suite passed 153 tests in 316.95 seconds. | Windows Application Control blocked the prior mypy check. |
| 19 | Development comparisons and limitations | Pass | All five policies reached terminal outcomes on the 12 frozen cases in v3. The paired raw outcomes and metrics reproduce offline. | The panel is small, verified coverage is low and no challenger advantage was established. |
| 20 | All 30 held-out tasks untouched | Pass | Frozen tree unchanged, no held-out inputs or labels read and read-only held-out outcome metadata count zero for three development owners. | Held-out evaluation remains gated. |

The current scope preserves the capability champion, restricted learned challenger, null numerical reliability and disabled semantic acceptance. No new models or thresholds were trained. The authorized follow-up below documents the learned arm and the remaining budget compatibility blocker. Phase 5A remains gated. The current artifact inventory and checksums are recorded with the final review.


### Consolidated regression and remaining action

The single consolidated live run reported **152 passed, zero failed and zero skipped in 311.82 seconds**, with six existing scikit-learn warnings. Ruff lint, formatting and the dependency lock check passed. Windows Application Control blocked the installed mypy DLL. The completed regression log contained no matches for the local runtime and migration credentials or fixture tokens. [Regression log (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Test status](../artifacts/phase4/final-review-v1/regression-status.json) · [Modified files and artifact inventory (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Final-review checksums (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Paired checksums (source reference)](PUBLIC_RELEASE.md#omitted-material)

Gate 19 remains partial. The authorized follow-up below supersedes the original authorization blocker. Phase 5A readiness remains pending Gate 19 and explicit approval. The corpus remained frozen and the metadata-only audit found zero held-out benchmark results visible to the three checked development owners. No commits or pushes were made.

### Gate 19 authorized learned arm · 4 December 2026

The temporary loopback evaluation process admitted only the existing isolation-a owner to learned routing. Isolation-b and pilot authenticated and received HTTP 403 for explicit learned previews. All three received HTTP 403 on normal backend startups before evaluation, after evaluation and after read-only diagnostic probes. The capability default, unset numerical reliability and disabled semantic acceptance remain in effect. Runtime authorization files, database permissions and RLS were unchanged.

The learned arm submitted all 12 frozen cases once, in their original relative order, using the unchanged 120-second deadline and 64-output-token cap. It reused the same three owner-scoped evidence document IDs as the capability graph policies. All ten generation-dependent requests reached the authorized compiler and returned HTTP 422 with graph_route_infeasible. The two direct symbolic graphs reached terminal execution. The powers case completed correctly and the fraction-equation case abstained with a correct candidate under the offline rubric. The evidence requests stopped before retrieval or generation.

The trusted learned artifacts loaded successfully. Under the existing Phase 2C policy, Qwen correctness predictions are only available at the trained 256-token cap. A metadata-only preview at 64 tokens returned NO_FEASIBLE_ROUTE. A metadata-only preview at 256 tokens selected Qwen 1.5B and reported raw estimates. These probes launched no generation. The panel and serving predictor guards were preserved.

| Policy | Correct / 12 | Incorrect completed | Abstained | Pre-dispatch rejections | Verified coverage | Mean / median / p95 s | Output tokens | Strong calls |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| A · Fixed Qwen 1.5B | 3 | 9 | 0 | 0 | — | 4.86 / 2.43 / 17.55 | 129 | 0 |
| B · Fixed Qwen 7B | 2 | 10 | 0 | 0 | — | 10.67 / 11.44 / 15.77 | 175 | 12 |
| C · Capability | 5 | 7 | 0 | 0 | — | 9.97 / 10.88 / 15.14 | 133 | 0 |
| D · Capability + verification | 2 | 0 | 10 | 0 | 16.7% | 14.87 / 9.52 / 32.03 | 130 | 1 |
| E · Learned + verification | 1 | 0 | 1 | 10 | 8.3% | 5.95 / 5.95 / 6.67 | No generation | 0 |

Arm E had zero false acceptances, one correct-candidate rejection, zero escalations, and zero observed budget violations across its two admitted graphs. Total verifier wall time was 349 ms. Model load and switching overhead were unavailable because no generation ran. Arm D had zero false acceptances, four correct-candidate rejections and five escalations. One yielded a correct accepted improvement, two improved the offline candidate score and three remained unsuccessful by recorded signals. Its verifier wall time totaled 8.30 seconds and observed provider loading totaled 55.91 seconds.

With rejections counted as no correct answer, E trailed A through D by 16.7, 8.3, 33.3 and 8.3 percentage points respectively. The paired bootstrap is descriptive on this small development panel. E latency covers only two symbolic cases in a separate execution wave. Execution order, residency and infrastructure timing confound latency comparisons. Equivalent document references were verified, and E supplies no end-to-end retrieval evidence.

Two offline replays reproduced five derived files byte for byte. The original four executed arms and all six v1 checksums verified. Focused routing and verification regression tests passed 34/34. The application was unchanged and the consolidated live result remains 152 passed, zero failures and zero skips. The frozen corpus path has no Git difference from HEAD and no held-out inputs or labels were accessed. [Versioned raw results (source reference)](PUBLIC_RELEASE.md#omitted-material) · [All four paired comparisons](../artifacts/phase4/paired-comparison-v2/learned-vs-all.json) · [Budget compatibility](../artifacts/phase4/paired-comparison-v2/compatibility.json) · [Reproducibility and checksums (source reference)](PUBLIC_RELEASE.md#omitted-material)

The final review confirms Gates 1–15 and 17–18 passed, Gate 16 passed for the tested boundaries, and Gate 20 passed. Gate 19 remains partial pending an approved evaluation design compatible with the learned predictor and a full learned verification arm. Phase 4 remains open and Phase 5A remains gated on completion and explicit approval.

Phase 6 security review should retain the Session Pooler observation that client-to-pooler TLS was observed while the PostgreSQL-side TLS probe returned false. Review endpoint hostname verification and the upstream transport separately. The migration connection was unchanged.

### Gate 19 predictor-compatible comparison · 4 December 2026

The v1 and v2 artifacts retain the original 64-token budgets and outcomes, including all twelve learned submissions in v2. The independent v3 evaluation reused the twelve tasks, scoring rubric, rotating order, existing isolation-a evidence documents and trusted predictor. The manifest and all 60 request payloads were written before inference. The read-only preflight compiled all 36 graph requests, including ten generation-dependent learned graphs. It also constructed six retrieval revisions and two larger-model revisions under their respective reserves. Actual revision selection remained verifier-driven.

All five arms used the same 120-second deadline and 256-token initial generation cap. The graph contract supports a separate aggregate allowance, with v3 fixed at 304 tokens. Verified evidence graphs reserved 32 tokens and the verified structured fixture reserved 48 tokens. The fixed arms and unverified capability graphs could use up to 256 tokens for their single generation route. Only the verified arms could spend a reserve on a verification-driven revision. The existing 12-attempt graph limit, two verification attempts, one revision and per-node bounds remained in force. The fixed run API retains its earlier 256-token limit. Existing lower graph budgets preserve their prior behavior.

Ollama calls were serialized in one rotating evaluation wave with natural residency and no forced eviction. The original temperature, seed, context size and model tags were retained. Polling retries remained read-only. The 256-token cap addresses the supported training configuration without extrapolating route correctness to different caps or changing answer-verification policy. Numerical answer reliability remains unset and semantic acceptance disabled.

| Policy | Correct / 12 | Incorrect answers | Abstained | Verified coverage | Mean / median / p95 s | Input / output tokens | Qwen 7B calls |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| A · Fixed Qwen 1.5B | 3 | 9 | 0 | — | 4.00 / 2.45 / 7.94 | 1079 / 129 | 0 |
| B · Fixed Qwen 7B | 2 | 10 | 0 | — | 10.26 / 11.56 / 14.47 | 1079 / 175 | 12 |
| C · Capability | 5 | 7 | 0 | — | 10.20 / 10.87 / 16.50 | 957 / 133 | 0 |
| D · Capability + verification | 2 | 0 | 10 | 16.7% | 14.95 / 9.49 / 32.30 | 1352 / 176 | 1 |
| E · Learned + verification | 2 | 0 | 10 | 16.7% | 14.57 / 6.79 / 33.56 | 1352 / 183 | 2 |

Every policy recorded twelve terminal outcomes. There were zero pre-dispatch rejections, runtime failures, timeouts or observed budget violations. All ten generation-dependent learned graphs used actual predictor estimates and completed generation. The challenger selected Qwen 1.5B for nine initial generations and Qwen 7B for one. Its other 7B invocation was a revision. The two directly symbolic graphs followed the same deterministic compiler as the capability graphs.

Each verified policy accepted two correct answers, recorded zero observed false acceptances, and rejected four candidates scored correct offline. Each committed five escalations, comprising three retrieval retries, one symbolic correction and one larger-model retry. The arithmetic correction produced one newly accepted correct answer in each policy. The call-sign retrieval improved the candidate without acceptance. The two ferry retries and the larger-model retry remained unsuccessful in each policy by the recorded policy signals. No structural repair was observed.

D and E accumulated 8.13 and 7.28 seconds of verifier wall time. Provider loading totaled 57.82 and 53.80 seconds, with nine and seven observed switches. Switched loads averaged 4.87 and 4.85 seconds. Provider load, node, verifier and request timing may overlap. Strong-model invocation occurred on one of twelve D tasks and two of twelve E tasks. Recorded terminal verification decisions retained null numerical reliability.

E tied D and B on overall accuracy and trailed A and C by 8.3 and 25.0 percentage points. E averaged 0.39 seconds faster than D while its observed p95 was 1.27 seconds slower. The task-paired comparison is descriptive. The 12-task panel includes two constructed fixtures, observed p95 is the maximum, and rotating execution still couples latency to natural residency. No challenger superiority, gain against a fixed baseline, or general false-acceptance rate is established by this panel.

Only isolation-a could use learned routing in the evaluation backend. An ordinary backend startup restored HTTP 403 for all three development principals immediately afterward. The application default remains capability, and the trained predictor, verification thresholds, PostgreSQL grants, and forced RLS were unchanged. The 30 held-out tasks were not opened or executed.

Two offline replays reproduced the four derived metric and score files byte for byte from the 60 raw rows. The frozen request payloads matched every submitted row. All v1 and v2 artifact checksums verified. Gate 19 passed because all five policies ran under matched development conditions, the learned arm exercised generation, verification and escalation, and the comparison preserves and reproduces the unfavorable outcomes. [Raw outcomes (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Paired statistics](../artifacts/phase4/paired-comparison-v3/paired.json) · [Verification and residency metrics](../artifacts/phase4/paired-comparison-v3/metrics-extra.json) · [Preflight (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Reproducibility](../artifacts/phase4/paired-comparison-v3/reproducibility.json) · [Checksums (source reference)](PUBLIC_RELEASE.md#omitted-material)

The compatible-budget change passed 35 focused routing and verification tests. The consolidated live suite passed **153 tests with zero failures, zero errors and zero skips in 316.95 seconds**, with six existing scikit-learn warnings. Ruff lint and formatting and the offline lock check passed. [Consolidated run (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Regression status](../artifacts/phase4/paired-comparison-v3/regression-status.json)

All 20 Phase 4 engineering gates passed within their documented scope. Gate 16 retains the tested-boundary limitation and external Ollama termination remains unconfirmed. Phase 4 engineering work is complete and ready for acceptance review. Phase 5A is ready for an approval decision. No Phase 5 or Phase 6 work started.

### Final approval and checkpoint

Phase 4 received final engineering approval with all 20 gates passed within their documented scope and 153 consolidated live tests passed. Phase 5A is ready for separate authorization. The existing graph schema and migrations are sufficient for Phase 4. The checkpoint includes credential-safe Alembic connection handling and requires no new database migration.
