# Phase 2A dataset engineering and correctness audit

1 December 2026 · SNH-AI-02

The 50-task development gate contains 100 real Qwen outcomes and 15 real SymPy outcomes. The panel also records 35 explicitly ineligible SymPy candidates. The 30 held-out tasks have no route outcomes. Phase 2A used the Phase 1 API, single Ollama dispatcher, component registry and owner-scoped PostgreSQL persistence. The scored panel is a local versioned export. The separate residency panel repeats one of the selected tasks.

## Pilot correctness

All 20 original outcomes matched the persisted benchmark, run and attempt records. Five of the 11 incorrect outcomes contained mathematical errors. Six recovered the required content and missed a format or citation requirement. Three scorer edge cases were corrected in the separate audit rubric. All observed original and rescored totals are 4/10 for Qwen2.5 1.5B and 5/10 for 7B. The original Phase 1 export, initial export and manifest retained their checksums. The [pilot audit](PILOT_ERROR_ANALYSIS.md) lists all inputs, answers, scores, stop reasons, output tokens and timing.

## Frozen dataset and split

| Split | Tasks | Families | Executed in the main panel |
| --- | ---: | ---: | ---: |
| Training | 90 | 18 | 35 |
| Validation | 30 | 6 | 15 |
| Held-out test | 30 | 6 | 0 |
| Total | 150 | 30 | 50 |

The full corpus has 60 easy, 60 medium and 30 difficult tasks. The gate includes 20 easy, 20 medium and 10 difficult tasks. All 150 normalized prompts are unique. The manifest hashes are reproducible from the pinned Python environment. The [dataset card](DATASET_CARD_PHASE_2A.md) records category counts, provenance, rubric, difficulty and split limitations. The [frozen manifest](../benchmarks/datasets/neuroroute-150-v1/manifest.json) records task selections and file digests. Individual task and prompt digests are in the [split assignments](../benchmarks/datasets/neuroroute-150-v1/split-assignments.jsonl).

The 50-task gate covers seven of nine categories and all six split strata. It includes algebra and numerical word problems. Direct arithmetic and structured interpretation groups remain outside the observed panel. Category proportions differ across splits because the small validation and test sets preserve whole families. The 50 tasks represent ten correlated families.

## Measured route outcomes

| Route | Correct | Incorrect | Execution failures | Ineligible |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5 1.5B | 11 | 39 | 0 | 0 |
| Qwen2.5 7B | 15 | 35 | 0 | 0 |
| SymPy | 15 | 0 | 0 | 35 |

| Category | 1.5B correct / scored | 7B correct / scored | SymPy correct / scored |
| --- | ---: | ---: | ---: |
| Algebra | 0/15 | 1/15 | 15/15 |
| Classification | 4/5 | 3/5 | Ineligible |
| Evidence-grounded | 2/5 | 3/5 | Ineligible |
| Factual QA | 0/5 | 2/5 | Ineligible |
| Instruction following | 0/5 | 0/5 | Ineligible |
| Logic | 5/10 | 6/10 | Ineligible |
| Multi-step | 0/5 | 0/5 | Ineligible |

Both LLMs were correct on 9 tasks, only 1.5B was correct on 2, only 7B was correct on 6, and both were incorrect on 33. SymPy solved every eligible task. It received authored structured inputs for eligible math. This input is available before execution and requires no text-to-symbolic parser. Eligibility, output correctness and execution state remain distinct in the [raw checkpoint (public projection)](../artifacts/phase2a/neuroroute-150-v1-outcomes.public.jsonl). All 100 LLM requests ended with provider stop reason `stop`. Short-answer, citation and formatting requirements can all affect the correctness label. The results are imbalanced toward incorrect Qwen answers and entirely toward correct SymPy outputs within the eligible development slice.

## Latency and collection throughput

The fixed routes used the same 2,048-token context, up to 256 output tokens, temperature 0, seed 42 and `concise-v1` prompt version. Ollama work was serialized with 50 requests to the 1.5B model followed by 50 to the 7B model. The small route observed one cold start and 49 warm runs. The strong route observed one small-to-strong switch and 49 warm runs. The CPU symbolic batch followed. Model-grouped timings describe warm-heavy workloads.

| Route | Run wall observations | Mean s | p50 s | p90 s | p95 s | Mean load s | Mean generation s | Mean collector s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5 1.5B | 50 | 1.836 | 1.732 | 1.888 | 1.922 | 0.086 | 0.110 | 5.571 |
| Qwen2.5 7B | 50 | 2.257 | 1.993 | 2.319 | 3.122 | 0.185 | 0.298 | 5.641 |
| SymPy | 15 | 1.778 | 1.753 | 1.854 | 1.883 | Unavailable | Unavailable | 5.306 |

Run wall time includes backend database staging and adapter execution. Provider load and generation are separately measured. Collector time includes HTTP submission, terminal polling and attempt retrieval. Energy and monetary cost are unavailable. The stored [throughput report](../artifacts/phase2a/throughput-v1.json) includes latency percentiles, observation counts and per-route estimates.

The 115 eligible executions took 640.2 summed client seconds, or 10.78 outcomes per minute. The first database submission through the last terminal timestamp spanned 656.3 seconds, yielding 10.51 per minute. This window includes the checkpoint interruption and recovery. One Windows file-access error interrupted a checkpoint write after the LLM batches. Resume reused the same scoped execution identities. A subsequent replay added zero rows, resumed all 150 candidate rows and reproduced the checkpoint byte for byte.

The remaining development work consists of 140 Qwen and 10 symbolic outcomes. The reserved test work consists of 60 Qwen and 10 symbolic outcomes. Using the observed per-route collector means gives about 14.0 minutes for the remaining development work and 6.5 for a similarly grouped test run. These are throughput estimates. Mixed-residency evaluation, startup time, interruptions and longer answers can change the duration.

## Development-only oracle

The retrospective oracle sees every observed outcome and picks the lowest measured run wall time among correct eligible routes. It found a correct result on 31/50 tasks (62%), including 17/50 with the two LLM routes alone. No eligible route returned a correct result on 19 tasks. The [oracle export](../artifacts/phase2a/development-oracle-v1.json) identifies those tasks and the eligible route selection totals.

The fastest correct choice was 1.5B on 9 tasks, 7B on 8 and SymPy on 14. Across the 15 tasks the 7B model answered correctly, choosing the fastest correct route saved 0.091 s per task on average and 1.370 s in total. On the 9 tasks both LLMs answered correctly, choosing the faster correct LLM saved 0.152 s on average against fixed 7B. The oracle invoked 7B eight times compared with 50 for fixed 7B. Of the 42 fewer invocations, 23 were answered correctly by a different route and 19 were abstentions. The latency comparison uses the observed grouped conditions and excludes the cost of discovering correctness. The oracle is an upper bound on observed development correctness and supplies no deployable policy or held-out performance claim.

## Controlled residency

The separate run reused `fraction-equation-01` from the 50-task development gate for two repeats of each intended condition. Twelve intended comparisons and two setup calls yielded 14 completed runs. Each intended condition was confirmed by observed before/after residency. Cold calls requested an unload of the resident target and observed an empty set before generation. Warm calls observed the target already resident. Each switch observed only the source before dispatch and the destination afterward.

| Confirmed condition | Run wall s, repeats | Provider load s, repeats | Generation s, repeats |
| --- | ---: | ---: | ---: |
| 1.5B cold | 4.159, 4.231 | 2.509, 2.583 | 0.087, 0.082 |
| 1.5B warm | 1.491, 1.450 | 0.011, 0.010 | 0.067, 0.068 |
| 7B cold | 12.528, 12.505 | 7.666, 7.410 | 3.008, 3.068 |
| 7B warm | 4.695, 4.661 | 0.008, 0.008 | 2.982, 2.990 |
| 1.5B → 7B | 13.534, 13.349 | 8.741, 8.560 | 3.052, 3.046 |
| 7B → 1.5B | 7.351, 6.690 | 5.860, 5.036 | 0.089, 0.090 |

Cold run wall time includes the explicit unload request. The component records provider load and generation separately. The [probe checkpoint (source reference)](PUBLIC_RELEASE.md#omitted-material) contains observed models, stop reasons, tokens, unload acknowledgements, input and model identities by reference, and all attempts. Two repeats on one task provide evidence of both switch directions and limited evidence for latency prediction across workloads. These observations should remain distinct from the warm-heavy grouped collection when characterizing latency. Phase 1 also measured switching, with preliminary run wall ranges of 10.67–10.99 s from small to strong and 6.61–7.00 s from strong to small.

## Evidence files

| Area | Files |
| --- | --- |
| Frozen corpus | `benchmarks/datasets/neuroroute-150-v1/{manifest.json,development-tasks.jsonl,held-out-tasks.jsonl,split-assignments.jsonl}` |
| Run evidence | `artifacts/phase2a/{neuroroute-150-v1-outcomes,residency-v1,pilot-rescored-v2}.jsonl` |
| Reproducible analyses | `artifacts/phase2a/{validation-v1,throughput-v1,development-oracle-v1}.json` |
| Dataset, collection and audit code | `ml/prepare/{phase2a,phase2a_tasks}.py`, `ml/collect/phase2a.py`, `ml/evaluate/{phase2a,pilot_audit}.py`, `benchmarks/runner/phase2a_residency.py` |
| Regression coverage and Git attributes | `backend/tests/unit/test_phase2a.py`, `.gitattributes` |
| Reports | `docs/{DATASET_CARD_PHASE_2A,PILOT_ERROR_ANALYSIS,PHASE_2A_REPORT}.md` |
| Updated files | `ml/collect/pilot.py`, `README.md`, `docs/{PROJECT_STATUS,REQUIREMENTS_TRACEABILITY}.md` |

An owner-scoped PostgreSQL reconciliation verified 129 distinct Phase 2A run IDs, idempotency keys, request fingerprints and persisted attempts against the 115 eligible outcomes and 14 residency probes. It used the existing runtime account in a read-only transaction. The corpus manifest SHA-256 is `35e5762c6aeb55c11f630624dd1a50786e4b8d64611e4e6431ee5669aa0ed39e`. The collected outcome artifact SHA-256 is `4141c719739a8154e1359e2848b6d6140b9280e457a16d0779b795b4d884e9a9`.

## Verification and acceptance

| Check | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| `python -m pytest -q` with live tests disabled | 34 | 0 | 5 |
| `NEUROROUTE_LIVE_TESTS=1` and `python -m pytest -q` | 39 | 0 | 0 |

The full live run included all 28 Phase 1 tests and 11 Phase 2A tests. `uv lock --check --offline` resolved all 41 locked packages. Ruff lint and format checks passed, and mypy passed on 24 source files. A fresh dataset build matched the four frozen files byte for byte. Recomputing the three analysis reports produced byte-identical outputs.

| Phase 2A gate | Result and evidence |
| --- | --- |
| 1. Preserve original pilot | Passed. The original export, initial engineering export and task manifest retained their SHA-256 digests. |
| 2. Audit incorrect pilot outcomes | Passed. All 20 pilot runs were audited, including the 11 incorrect results. |
| 3. Correct demonstrated scoring defects | Passed. Three defects are covered by tests and a separate rerunnable v2 scorer. Recorded totals stayed the same. |
| 4. Validate the 150-task manifest | Passed. All 150 tasks, metadata and file hashes validated. |
| 5. Reproduce group-isolated splits | Passed. Rebuilt artifact bytes matched and the leakage tests passed. |
| 6. Complete the authorized 50-task gate | Passed. Both Qwen baselines ran on 35 training and 15 validation tasks. |
| 7. Account for every eligible route | Passed. 115 real results and 35 explicit ineligible candidates completed the Cartesian panel. No execution failures or missing binary labels occurred among eligible runs. |
| 8. Preserve actual telemetry | Passed. Raw artifacts and owner-scoped persistence matched for the 115 main executions and 14 residency probes. |
| 9. Preserve held-out isolation | Passed. The collector only loaded scored task definitions from the development file. The 30 held-out tasks had zero route execution in this phase. |
| 10. Pass validation and regression tests | Passed. All 39 tests passed with the live suite enabled. |
| 11. Measure throughput | Passed. Both client-time and database-window rates were recorded. |
| 12. Document the development-only oracle | Passed. Paired outcomes and retrospective correctness, latency, abstentions and invocation counts are reproducible. |

All 12 Phase 2A acceptance checks passed. The remaining 70 development tasks, held-out evaluation and routing-model work require their respective approvals. Work stopped at the 50-task gate. No routing model was trained.
