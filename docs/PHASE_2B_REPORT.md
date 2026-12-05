# Phase 2B development dataset and supervised models

1 December 2026 · SNH-AI-02

## Development dataset

The frozen manifest has 90 training tasks across 18 families and 30 validation tasks across six families. The complete development panel contains 360 candidate records, including 240 primary Qwen outcomes, 25 executed symbolic outcomes and 95 symbolic ineligibility records. All 150 Phase 2A candidate rows were preserved in the expanded panel. The original checkpoint and frozen manifest retained their recorded SHA-256 digests. [Development outcomes (public projection)](../artifacts/phase2b/development-outcomes-v1.public.jsonl) · [Frozen manifest](../benchmarks/datasets/neuroroute-150-v1/manifest.json)

| Split | Qwen 1.5B correct / incorrect / failed | Qwen 7B correct / incorrect / failed | SymPy correct / ineligible |
| --- | --- | --- | --- |
| Train | 26 / 64 / 0 | 35 / 54 / 1 | 20 / 70 |
| Validation | 9 / 20 / 1 | 9 / 21 / 0 | 5 / 25 |
| All development | 35 / 84 / 1 | 44 / 75 / 1 | 25 / 95 |

| Category | Train | Validation |
| --- | ---: | ---: |
| Arithmetic | 10 | 0 |
| Algebra | 15 | 5 |
| Classification | 10 | 0 |
| Evidence-grounded | 15 | 5 |
| Factual | 5 | 5 |
| Instruction following | 5 | 0 |
| Logic | 10 | 5 |
| Multi-step | 10 | 5 |
| Structured | 10 | 5 |

Model-grouped collection added 150 real executions over 2,739 seconds from first submission to last terminal record, or 3.29 outcomes per minute. Summed per-job collector time was 2,741 seconds, or 3.28 outcomes per minute. The complete invocation took 3,074.584 seconds, including checkpoint validation, service calls outside job timings and ineligible records. App-level Ollama concurrency remained one.

The corpus supplied typed input for 25 eligible symbolic tasks. SymPy returned correct primary results on all 25, including 20 in training. There are zero negative training labels. The phase uses deterministic bounded capability eligibility and leaves symbolic correctness probability unavailable. [Symbolic policy and counts](../artifacts/phase2b/models-v1/symbolic-policy.json)

## Correctness audit

| Mutually exclusive diagnosis | Qwen outcomes |
| --- | ---: |
| Primary rubric pass | 79 |
| Mathematical error | 88 |
| Semantic content error in non-numeric task | 29 |
| Instruction content error | 10 |
| No final answer | 3 |
| Correct content with numeric or text format differences | 12 |
| Correct cited content with answer-format differences | 15 |
| Correct content with wrong citation identifier or placement | 2 |
| Execution deadline | 2 |
| Truncation observed | 0 |

The original rubric and all primary labels were retained. The separate, checkpoint-pinned `development-content-review-v1` inspection counted 108 content matches, 130 content errors and two unavailable answers. It uses mechanical checks and model-assisted inspection against the development key without an independent annotator. For example, `linear-03/qwen-fast` returned `x = 10` where the numeric rubric expected `10`. `studio-license-05/qwen-fast` gave the right room count with an incorrect citation marker. The reorder outputs contained content and ordering errors despite using the requested delimiter. No primary scoring implementation defect was confirmed. Exact-match and citation constraints explain part of the primary failure rate and are documented separately from mathematical and semantic failures.

There were 238 provider `stop` endings. The maximum measured output was 90 tokens. `water-cycle-03/qwen-fast` and `filter-01/qwen-strong` ended at the execution deadline without usable answers. There was no observed evidence that the 256-token cap caused failure. The work used the original prompt and generation configuration. [Per-outcome audit](../artifacts/phase2b/models-v1/correctness-audit.json)

## Validation results

All fitted models used four family-isolated training folds, fixed seed 42 and fold-local preprocessing. Classification trained on 180 outcomes with 61 positives and 119 operational negatives. Validation had 18 positives and 42 negatives across 60 outcomes. Latency trained on 179 completed primary runs plus 12 controlled training runs and scored 59 completed primary validation runs. The two deadline failures remain in the audit and operational correctness targets. [Training protocol](ML_TRAINING_REPORT.md) · [Feature definitions](FEATURE_ENGINEERING.md) · [Fold assignments and individual scores](../artifacts/phase2b/models-v1/cross-validation.json)

| Correctness candidate | Grouped CV log loss | Validation log loss | ROC-AUC | PR average precision | Brier |
| --- | ---: | ---: | ---: | ---: | ---: |
| Empirical route prior | 0.6521 | 0.6200 | 0.500 | 0.300 | 0.214 |
| Lexical logistic | 0.6104 | 0.5399 | 0.747 | 0.520 | 0.186 |
| **Lexical gradient boosting** | 0.6328 | **0.5390** | 0.735 | 0.481 | 0.182 |
| Lexical random forest | 0.6342 | 0.5539 | 0.663 | 0.456 | 0.191 |
| Semantic logistic, PCA 2 | 0.6021 | 0.5292 | 0.791 | 0.555 | 0.176 |
| Semantic gradient boosting, PCA 2 | 0.6547 | 0.5685 | 0.683 | 0.421 | 0.194 |
| Semantic random forest, PCA 2 | 0.6557 | 0.5696 | 0.693 | 0.451 | 0.194 |
| Combined logistic, PCA 4 | 0.6107 | 0.5404 | 0.757 | 0.507 | 0.186 |
| Combined gradient boosting, PCA 2 | 0.6606 | 0.5421 | 0.782 | 0.484 | 0.184 |
| Combined random forest, PCA 2 | 0.6364 | 0.5358 | 0.782 | 0.537 | 0.181 |

The depth-1 lexical booster falls within the predefined 0.01 log-loss margin of the best fitted candidate. Its 16 input fields become 17 transformed features. Semantic candidates used 388 inputs and 7 transformed features. Combined candidates used 400 inputs and 19–21 transformed features. The selected model's fold log losses were 0.5725, 0.8738, 0.6386 and 0.4465. The selected model's paired validation-family log-loss difference versus the prior was −0.0810, with a descriptive 95% interval of [−0.1713, −0.0007]. Selection on six validation families limits the strength of this evidence.

| Validation at the descriptive 0.5 cutoff | Accuracy | Balanced accuracy | Precision | Recall | F1 | TN / FP / FN / TP |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Empirical route prior | 0.700 | 0.500 | Unavailable | 0.000 | 0.000 | 42 / 0 / 18 / 0 |
| Selected lexical booster | 0.733 | 0.619 | 0.600 | 0.333 | 0.429 | 38 / 4 / 12 / 6 |

Selected classifier accuracy was 24/30 for 1.5B and 20/30 for 7B. Each represented validation category has 10 route rows. Accuracy was 1.00 for algebra, 0.50 for evidence-grounded, 0.60 for factual, 0.50 for logic, 1.00 for multi-step and 0.80 for structured. All-negative categories can score highly under accuracy, so read these with class support and confusion matrices. [Candidate metrics, confusion matrices and strata](../artifacts/phase2b/models-v1/model-comparison.json) · [Validation predictions](../artifacts/phase2b/models-v1/validation-predictions.json)

| Latency candidate | Grouped CV MAE (ms) | Validation MAE (ms) | RMSE (ms) | Median absolute error (ms) | R² |
| --- | ---: | ---: | ---: | ---: | ---: |
| Route and residency median | 188.4 | 233.1 | 458.4 | 123.7 | 0.898 |
| Ridge | 336.1 | 286.4 | 509.7 | 163.9 | 0.874 |
| **Gradient boosting** | 214.3 | **226.0** | 431.7 | 149.6 | 0.910 |
| Random forest | 486.7 | 292.0 | 623.4 | 128.1 | 0.812 |

The depth-2 booster is the simplest fitted model within 50 ms of the best fitted candidate. It uses 19 inputs and 23 transformed features. Its four CV MAEs were 261.3, 245.7, 140.9 and 209.4 ms. On validation its mean absolute error was 7.1 ms lower than the empirical baseline, with a paired family interval of [−36.8, 23.9] ms. The baseline led in grouped CV and the separate controlled diagnostic. The evidence leaves learned latency improvement unresolved.

| Validation regime | Completed rows | Selected MAE (ms) |
| --- | ---: | ---: |
| 1.5B, all states | 29 | 158.6 |
| 7B, all states | 30 | 291.1 |
| Warm | 56 | 218.7 |
| Cold | 2 | 233.9 |
| Switch | 1 | 620.4 |

The two Phase 2B training prompts contributed two measured runs per route in each cold, warm and switching condition. Twelve separate Phase 2A runs on one validation prompt supplied four observations per condition. The selected model's cold, warm and switching MAE on those diagnostic runs was 2.52 s, 1.51 s and 1.81 s, versus 2.03 s, 1.48 s and 1.23 s for the median baseline. At a descriptive 2 s budget on completed primary validation calls, the model produced eight false-feasible and one false-infeasible estimate. The baseline produced 19 and zero. At 5 s, 10 s and the configured 90 s budget both estimators had zero errors on this completed-only subset. Treat those larger-budget counts in light of sparse support and the two separately recorded deadline failures. [Per-condition and budget errors](../artifacts/phase2b/models-v1/model-comparison.json)

Provider loading, prompt evaluation, generation and queue time have separate measured summaries. The learned target remains total completed-run wall time because the residency observations are sparse and fixed configuration and serial collection yield limited queue and budget variation. The two failed run walls were 1,271.18 s and 189.85 s, with adapter wall under 2 ms in both records. The elapsed delay occurred outside that measured adapter segment. Its cause is unresolved. These timings are retained and show why a configured deadline alone cannot establish an observed end-to-end bound. The phase makes no tail-latency claim. [Latency component summaries](../artifacts/phase2b/models-v1/latency-components.json)

## Feature value and overhead

A best-model comparison across feature families yielded validation log loss of 0.5390 lexical, 0.5292 semantic and 0.5358 combined. Semantic-only improved the point estimate by 0.0098 and had higher ROC-AUC and average precision. Its 0.5-cutoff recall was 0.167 versus 0.333 for the lexical winner. Across 2,400 lexical extraction observations, median was 0.063 ms and the 90th percentile was 0.128 ms.

| Resident Qwen route | MiniLM backend wall (two runs) | MiniLM provider load | Qwen reload | Total added backend wall including reload |
| --- | --- | --- | --- | --- |
| 1.5B | 5.63, 5.66 s | 3.98, 3.97 s | 3.05, 3.88 s | 8.65, 9.35 s |
| 7B | 5.42, 5.40 s | 3.83, 4.02 s | 7.05, 7.82 s | 12.65, 12.04 s |

All four MiniLM calls evicted the resident Qwen model. MiniLM client-observed times, including submission and polling, were 8.47–9.26 s. The 15 offline MiniLM batches delivered all 120 vectors through the registered adapter. Their run walls were 3.99–6.06 s per batch. The observed loss difference supports using lexical features on this workstation under the predefined tolerance. A separately measured CPU embedding implementation remains an option if stronger semantic benefit is established. [Measured embedding and reload pairs](../artifacts/phase2b/models-v1/feature-overhead.json)

Task-block permutation increased selected-model log loss by 0.118 for lexical features and 0.000 for route features. In the lexical logistic candidate, the largest standardized coefficient magnitude was for digit ratio (−0.645). The fast-route indicator was −0.311. For the latency booster, joint route-and-state permutation increased MAE by 178 ms, versus 7 ms for lexical features. These estimates describe predictive associations on this validation slice. [Coefficients, ablations and permutation results](../artifacts/phase2b/models-v1/feature-importance.json)

## Offline routing analysis

All candidate estimates use a common hypothetical state with the 1.5B model resident. The rule chooses eligible SymPy, otherwise 1.5B. The learned simulation uses the same symbolic capability policy, then the selected Qwen success estimate with a latency tie-break. The classifier gave equal Qwen estimates for these requests, and the latency tie-break favored 1.5B. The retrospective oracle sees all recorded eligible outcomes and chooses the fastest correct result, if one exists.

| Strategy | Correct / 30 | Abstentions | 7B selections | Historical mean wall (s) | Historical median wall (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed 1.5B | 9 | 0 | 0 | 44.30 | 1.69 |
| Fixed 7B | 9 | 0 | 30 | 2.47 | 2.07 |
| Rule-based | 14 | 0 | 0 | 44.30 | 1.69 |
| Learned simulation | 14 | 0 | 0 | 44.30 | 1.69 |
| Retrospective oracle | 20 | 10 | 6 | 1.98 | 1.73 |

The 1,271-second failure dominates the historical mean of policies that select it. Oracle timing covers the 20 correct selections. All timings come from paired model-grouped observations, so the table describes neither live policy latency nor residency progression under the simulated request sequence. There is no observed learned selection gain over the rule. [Per-task choices, estimates and observations](../artifacts/phase2b/models-v1/offline-routing.json)

## Reproduction and artifacts

The correctness and latency search/refit took 18.73 s and 1.71 s on one CPU thread on the AMD Ryzen 7 7445HS workstation. The fitted artifacts are 9,635 B and 15,532 B, respectively. Replaying the collector added zero rows, resumed 360 candidates and preserved both the primary and 45-row probe checkpoints byte for byte. A second locked training run reproduced both model checksums, CV reports, validation predictions, feature schema, importance and routing outputs byte for byte. Loading from the trusted checksums reproduced valid offline inference. [Training manifest](../artifacts/phase2b/models-v1/training-manifest.json) · [Model cards](../artifacts/phase2b/models-v1/model-cards.json) · [Checksums](../artifacts/phase2b/models-v1/SHA256SUMS) · [Reproduction evidence](../artifacts/phase2b/reproduction-v1.json)

Read-only owner-scoped SQL reconciled 310 distinct executions, including the 265 primary runs and 45 Phase 2B probes. It compared run fields, request fingerprints, idempotency keys and attempt telemetry. It found zero reserved run keys across 30 held-out tasks and zero held-out benchmark results. Development loaded no held-out labels and the frozen splits were unchanged. [Persistence and held-out evidence](../artifacts/phase2b/persistence-v1.json)

| Changed area | Files |
| --- | --- |
| Existing collector and frozen development loader | `ml/collect/phase2a.py`, `ml/prepare/phase2a.py` |
| New bounded measurement and verification | `benchmarks/runner/phase2b.py`, `ml/evaluate/phase2b.py`, `ml/evaluate/phase2b_persistence.py` |
| New feature, fitting and artifact code | `ml/train/phase2b_features.py`, `ml/train/phase2b_data.py`, `ml/train/phase2b_models.py`, `ml/train/phase2b.py` |
| Regression coverage and lock | `backend/tests/unit/test_phase2b.py`, `pyproject.toml`, `uv.lock`, `.gitattributes` |
| Outcomes, probes, selected pipelines and evaluation exports | `artifacts/phase2b/` |
| Engineering reports and status | `docs/FEATURE_ENGINEERING.md`, `docs/ML_TRAINING_REPORT.md`, `docs/PHASE_2B_REPORT.md`, `docs/PROJECT_STATUS.md`, `docs/REQUIREMENTS_TRACEABILITY.md` |

## Acceptance and remaining questions

The final live command ran **56 tests with zero failures and zero skips**, including every Phase 1 and 2A regression. The final offline command reported 51 passed, zero failures and five live-test skips. An earlier live attempt produced 51 passes and four HTTP 503 failures. The readiness and owner-scoped component endpoints recovered, and the complete live rerun passed. Ruff lint and formatting passed. The locked dependency graph resolved 50 packages. Windows Application Control blocked the installed mypy binary and a temporary alternate launcher, so the optional static type check remains unverified.

| Gate | Result and evidence |
| --- | --- |
| 1. All development tasks | Passed. 90 training and 30 validation tasks accounted for. |
| 2. All primary LLM outcomes | Passed. 240 of 240 accounted for, including two deadline failures. |
| 3. Eligible symbolic outcomes | Passed. 25 executed and scored, with 95 explicit ineligibility records. |
| 4. Held-out isolation | Passed. The frozen assignment stayed intact, with zero scoped test run identities and benchmark results. |
| 5. Reproducible feature extraction | Passed. Feature schema, CV and predictions reproduced byte for byte from the same evidence. |
| 6. Pre-execution leakage checks | Passed. Typed feature validation rejects target fields and the pipeline consumes an explicit feature column list. |
| 7. Grouped cross-validation | Passed. Four disjoint training-family folds, with both routes and all controlled repeats kept together by family. |
| 8. Real correctness training | Passed. Logistic, forest and boosting candidates trained on 180 observed outcomes. |
| 9. Real latency training | Passed. Ridge, forest and boosting candidates trained on 191 measured executions. |
| 10. Development model selection | Passed. Both selections use the documented fixed tolerances and complete development metrics. |
| 11. Extraction overhead | Passed. Lexical extraction, MiniLM provider load, eviction and post-embedding Qwen reload measured. |
| 12. Artifact versioning | Passed. Versioned fitted pipelines, manifests, model cards, predictions and checksums exported. |
| 13. Serialized inference | Passed. Trusted checksum-verified model reload and inference reproduced. |
| 14. Preserve foundation | Passed. All Phase 1 and Phase 2A regressions passed and original Phase 2A evidence digests matched. |
| 15. Automated checks | Passed. Final live suite passed all 56 tests. |
| 16. Known limitations | Passed. Deadline outliers, sparse residency and validation support, unavailable symbolic probability and unresolved gains are documented. |

The 16 engineering gates passed. Whether learned routing improves on the capability rule, and whether learned latency improves on the residency median, remain unresolved. Calibration, production policy integration and held-out evaluation have separate approvals. Phase 2B was reviewed and approved at the engineering acceptance level.
