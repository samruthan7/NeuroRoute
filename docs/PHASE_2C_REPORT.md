# Phase 2C confidence calibration and routing optimization

1 December 2026 · SNH-AI-02 · Development evidence

The capability policy remains the default candidate. The residency-aware multi-objective policy is the experimental challenger. Both selected the same routes and achieved 14/30 on reused validation. The Phase 2B raw probability estimates remain the scoring strategy because sigmoid calibration worsened Brier score and log loss. The live API continues to execute caller-selected components. Phase 2D, Phase 3 and Phase 4 remain gated.

## Frozen evidence and calibration

The input manifest contains 90 training tasks across 18 families and 30 validation tasks across six families. The validated development checkpoint has 360 records, including 240 Qwen executions, 25 successful SymPy executions and 95 symbolic ineligibility records. The checkpoint rejects records outside expected development jobs. Phase 2C opened no held-out task contents and collected no held-out outcomes. The audited panel contains zero test outcomes. No dataset assignment or Phase 2B evidence artifact was changed.

Four outer grouped folds refit the full lexical classifier pipeline. Four inner grouped folds provide scores for a sigmoid inside each outer fit. The final calibrator fits outer training out-of-fold logits and is evaluated on frozen validation. The 60 validation records have 18 positive and 42 negative labels. Isotonic was omitted given sparse independent family support. Nested training Brier and log loss went from 0.2174 and 0.6429 to 0.2369 and 0.6686. Validation goes from 0.1817 to 0.1918 Brier and 0.5390 to 0.5688 log loss. Four-bin ECE changes from 0.0469 to 0.0468 on validation. Both proper scores favored the raw estimates. Route-wise tables, probability distributions, calibration bin counts and reliability diagrams are linked below.

SymPy uses typed grammar and operation eligibility. A training-only Beta(1,1) prior updated with 20 successes yields 0.9545 as the utility estimate. The illustrative 95% posterior interval is 0.839 to 0.999 under conditional independence. Five additional validation successes give 25 observed development successes overall. Family correlation and narrow covered operations constrain these results. Mathematical verification remains a separate post-execution concern.

[Calibration methods and full metrics](CONFIDENCE_CALIBRATION.md) · [Evidence manifest](../artifacts/phase2c/v1/manifest.json)

## Latency and CPU overhead

All errors are MAE in milliseconds. Primary validation uses 59 completed runs. The controlled diagnostics use 12 completed probes from one validation task, so even their overall error has limited independent support. Actual wall times and components are retained as measurements.

| Population | Count | Learned | Empirical | Hybrid |
| --- | ---: | ---: | ---: | ---: |
| Primary validation | 59 | 226 | 233 | 212 |
| Fast warm | 27 | 153 | 89 | 113 |
| Fast cold | 2 | 234 | 858 | 856 |
| Strong warm | 29 | 280 | 314 | 258 |
| Strong switching from fast | 1 | 620 | 515 | 265 |
| Controlled diagnostics | 12 | 1,946 | 1,582 | 1,680 |
| Fast cold, controlled | 2 | 1,740 | 1,116 | 1,109 |
| Fast warm, controlled | 2 | 319 | 236 | 261 |
| Fast switching from strong, controlled | 2 | 330 | 330 | 330 |
| Strong cold, controlled | 2 | 3,306 | 2,952 | 3,248 |
| Strong warm, controlled | 2 | 2,697 | 2,730 | 2,757 |
| Strong switching from fast, controlled | 2 | 3,284 | 2,129 | 2,375 |

Primary fast switching and strong cold cells are empty. Neither sample supports an unknown-residency or other-model-switch error estimate. The empirical estimator defaults to a route-and-residency median. Training cells below three observations and unknown states use the slowest observed training condition median. Warm Qwen 7B uses the hybrid because it improves primary MAE by 56 ms with support across at least three families. The selection rule required at least five observations, three families and a 50 ms gain for a warm override. Sparse transition diagnostics favor the empirical default overall.

The hybrid fits a lexical warm model on completed wall time minus provider load and queue. The remainder includes prefill, generation and service overhead. Inference adds condition-specific empirical loading and either the measured historical queue median or a supplied pre-execution wait estimate. Input complexity is lexical and the output cap is a pre-execution upper allowance. No reliable expected generated length or p95 latency model was established. The completed-only predictors cannot forecast failures and timeouts. The separate budget guard uses a historical completed-call maximum and optional queue wait.

A 60-candidate timing sample measured median/p90 CPU extraction of 0.089/0.123 ms and median/p90 candidate prediction of 7.660/9.396 ms. Prediction timing includes frame construction, raw and sigmoid inference and the latency alternatives. This is per candidate on the local checkout, and excludes policy ranking and dispatch. A live end-to-end accounting must include route scoring before dispatch. The policy never calls MiniLM in its default lexical path.

[Latency predictions and condition breakdowns](../artifacts/phase2c/v1/latency.json) · [Actual overhead timings](../artifacts/phase2c/v1/overhead.json) · [Utility, profiles, normalization and budget semantics](ROUTING_POLICY.md)

## Development policy comparison

All scored policies use the same 30 validation tasks and recorded outcomes. Each task starts from the recorded pre-dispatch fast-route residency for making predictions. The policy alternatives with forced strong or unknown residency are independent counterfactual inputs, with no sequential execution or transition simulation. Recorded means and medians use the original selected-route wall times, including terminal failures. The fast deadline-failure record for `water-cycle-03` contributes 1,271,180 ms and has no comparable pre-dispatch residency. This drives the 44-second mean. The row is preserved in the artifact and excluded from the completed-call latency fits.

The budget columns show predicted violations using the budget estimate and observed violations among residency-comparable selections at a diagnostic 5,000 ms threshold. For a policy with an explicit threshold, the comparison uses that configured threshold. The observed violation denominator requires a matching recorded residency for Qwen. Invocation rates and correctness use all 30 tasks. Latency and compute are means over selected records with values available. Compute is in LLM parameter-billion-token units. The oracle uses outcome labels after the fact.

| Policy | Correct / 30 | Coverage | Strong | Symbolic | Predicted ms | Recorded mean / median ms | Compute | Predicted violations | Observed violations / comparable |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed Qwen 1.5B | 9 | 100% | 0% | 0% | 2,133 | 44,298 / 1,687 | 449 | 3 | 2 / 29 |
| Fixed Qwen 7B | 9 | 100% | 100% | 0% | 11,196 | 2,467 / 2,073 | 2,096 | 30 | 0 / 0 |
| Capability | 14 | 100% | 0% | 17% | 2,161 | 44,296 / 1,693 | 380 | 3 | 2 / 29 |
| Raw learned | 14 | 100% | 0% | 17% | 2,161 | 44,296 / 1,693 | 380 | 3 | 2 / 29 |
| Sigmoid learned | 14 | 100% | 0% | 17% | 2,161 | 44,296 / 1,693 | 380 | 3 | 2 / 29 |
| Residency-aware multi-objective | 14 | 100% | 0% | 17% | 2,161 | 44,296 / 1,693 | 380 | 3 | 2 / 29 |
| Hybrid capability and learned | 14 | 100% | 0% | 17% | 2,161 | 44,296 / 1,693 | 380 | 3 | 2 / 29 |
| Retrospective oracle | 20 | 100% | 20% | 17% | 4,082 | 44,343 / 1,704 | 729 | 9 | 2 / 23 |

All eight rows have 0% abstention. Against capability, each of raw learned, sigmoid learned, multi-objective and hybrid gives 14 both correct, zero learned only, zero capability only and 16 neither. There are no route disagreements in these comparisons. The raw classifier emits equal scores for the two Qwen routes on every validation task. The same monotone sigmoid preserves those ties. In the base replay context Qwen 1.5B also has the lower predicted latency and compute. These observations explain why there is no learned secondary route choice under that context.

Multi-objective per-task frontiers contain Qwen 1.5B alone on 25 tasks and Qwen 1.5B with SymPy on five. For example, `fraction-equation-01` gives SymPy predicted success 0.9545, predicted latency 1,873 ms, and higher utility despite Qwen 1.5B's predicted 1,706 ms. At 2,000 ms, `unit-price-01` yields `NO_FEASIBLE_ROUTE` with Qwen feasibility envelopes of 7,632 and 11,338 ms. The full-coverage primary policy frontier has two distinct accuracy-latency points, the fixed-fast point and the 14/30 capability-equivalent point. Sensitivity cases can add points under different context assumptions. The comparison JSON retains ties.

## Sensitivity and remaining questions

| Alternative | Correct / 30 | Coverage | Strong | Symbolic | Predicted mean ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Accuracy-first, latency-first, resource-efficient | 14 each | 100% | 0% | 17% | 2,161 |
| Gamma zero, raw and sigmoid balanced | 14 each | 100% | 0% | 17% | 2,161 |
| Compute budget 1,210.25 | 14 | 100% | 0% | 17% | 2,161 |
| LLM-only | 9 | 100% | 0% | 0% | 2,133 |
| Unknown residency | 14 | 100% | 0% | 17% | 6,396 |
| Forced strong residency | 14 | 100% | 83% | 17% | 2,012 |
| Minimum estimated correctness 0.5 | 9 | 33% | 0% | 17% | 2,709 |
| Latency budget 2,000 ms | 0 | 0% | 0% | 0% | Unavailable |
| Latency budget 5,000 ms | 13 | 90% | 0% | 17% | 1,737 |
| Latency budget 10,000 ms | 14 | 100% | 0% | 17% | 2,161 |

Symbolic eligibility accounts for the five additional correct tasks relative to fixed fast. Forced strong residency changes 25 selections, turning six successes into failures and six failures into successes, for the same 14/30 total. Unknown residency makes the same choices but raises the central latency estimates. Thresholds trade coverage for selectivity. Reported evidence does not establish generalization, marginal accuracy benefit from learned routing, calibrated reliability, reliable tail prediction, or sequential live adaptive latency. The validation families were reused for model, calibration and policy development. Deployment-drift detection and the held-out benchmark are future questions.

[Policy comparison, paired outcomes and Pareto results](../artifacts/phase2c/v1/policy-comparison.json) · [Per-task predictions](../artifacts/phase2c/v1/policy-predictions.json) · [Sensitivity plot](../artifacts/phase2c/v1/policy-tradeoffs.svg) · [Decision records](../artifacts/phase2c/v1/decision-examples.json)

## Verification and files

The final full suite with live integration enabled passed 70, failed 0, and skipped 0 in 127.18 seconds. It included 14 Phase 2C cases and all five live integration cases. Ruff lint and changed-file format checks passed. The offline lock check resolved 50 packages. The previously documented Windows Application Control limitation leaves optional mypy unverified.

The replay reproduced evaluation tables and loaded model predictions. The first full run after extending the replay check failed an exact joblib byte comparison. The final check verifies each file digest and compares the loaded estimators' outputs. The final suite emitted six scikit-learn/SciPy warnings about the unused solver option `iprint`.

The Phase 2C output is versioned under `artifacts/phase2c/v1` with 16 checksummed artifacts covering fitted pipelines, calibration and latency evidence, policy configuration, predictions, charts and decision records. The implementation adds `ml/evaluate/phase2c.py`, `ml/evaluate/phase2c_estimators.py`, `ml/evaluate/phase2c_policy.py` and `backend/tests/unit/test_phase2c.py`. It adds a lexical-only option to `ml/train/phase2b_data.py`, three Phase 2C documents and updates project status and traceability. [SHA-256 checksums](../artifacts/phase2c/v1/SHA256SUMS)

| Gate | Evidence |
| --- | --- |
| 1. Held-out isolation | Zero test outcomes in the audited development panel and replay test guards against opening held-out tasks or using the network. |
| 2–4. Calibration and symbolic evidence | Nested grouped predictions, reused validation metrics, raw selection and a training-only symbolic reliability estimate. |
| 5–7. Three latency estimators and lexical overhead | Primary and controlled errors, training summaries, CPU-only execution guard and measured timing. |
| 8–12. Optimization and decisions | Typed policy inputs, four profiles, hard eligibility, budget guard, abstention, frontier and structured explanations. |
| 13–14. Replay and limitations | Reproducibility comparison, input hashes, bounded sensitivity and published limitations. |
| 15–16. Regression and required tests | 70 passed, 0 failed, 0 skipped in the final suite with live integration enabled. |

All 16 Phase 2C engineering gates passed. Phase 2D awaits explicit approval.
