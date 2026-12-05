# Phase 5A progress report

All 150 primary submissions and 85 ablation submissions reached recorded terminal outcomes under protocol `93fa47bfd2a75a1096e91ebb238dca52ec632006e1e248ff6bb4cf55adf97c2d`. Two offline replays reproduced the analysis. Capability routing with verification and escalation eliminated strong-model calls but took 3.3% longer on average and scored 43.3 percentage points below fixed Qwen 7B. An Ollama timeout compromised the controlled ablations. R6 performance acceptance remains open, and Phase 5B remains gated.

## Verified evidence

- The approved Git checkpoint was `fc7a76797a2347fb6edf74f92337c5be93878f33`. The working tree was clean at intake. Fourteen Phase 2B payloads matched their checksum manifest. All ten Phase 4 checksum manifests matched their 69 payload entries.
- The split audit verified the development and assignment file hashes and found 90 training, 30 validation and 30 test assignments across 18, six and six families respectively. There were no duplicate assignment IDs, duplicate prompt digests or cross-split families. The held-out task file remained unopened. Its contents, provenance and contamination checks remain pending.
- The host reported an AMD Ryzen 7 7445HS, NVIDIA RTX 3050 Laptop GPU with 6,144 MiB VRAM, and Ollama 0.40.19. Both registered Qwen tags and MiniLM were listed. The restricted database credential completed a read-only connectivity probe.
- All 36 Phase 4 development graph requests compiled. The probe checked the 256-token initial generation cap, eligible 32-token retrieval revisions and eligible 48-token larger-model revisions. Learned authorization was restricted to the designated evaluation owner and returned to its baseline after both development probes.

| Development probe | Observed result |
| --- | --- |
| A / implication-01 | Completed |
| B / implication-01 | Failed with provider_error. Separate retry completed |
| C / powers-01 | Completed |
| D / retrieval-call-sign-fixture | Abstained after a persisted revision |
| E / json-structure-fixture | Abstained after a persisted revision |

The development probes used different tasks across arms and support feasibility assessment. [Raw records and checksums (source reference)](PUBLIC_RELEASE.md#omitted-material)

## Acceptance gates

| Gate | Status and evidence |
| --- | --- |
| 1. Approved checkpoint and artifact integrity | Verified |
| 2. Frozen protocol | Sealed before the first held-out submission |
| 3. Development preflight | Passed. Recovered probes plus fixed-strong checks on the current provider |
| 4. Held-out integrity | Corpus validated during projection after sealing |
| 5. Label isolation | Serving receives only projected fields. Offline scorer requires both complete durable journals |
| 6. Five held-out policies | Passed. Thirty terminal submissions per policy |
| 7. All 150 submissions | Passed. 100 completed, 50 abstained, zero submission retries or duplicate slots |
| 8. Reproduced held-out correctness | Passed. Two matching offline replays |
| 9. Latency and telemetry | Passed. All 150 primary wall times observed and provider contributors reported separately |
| 10. Resource metrics and proxies | Passed for available counters. Energy and pricing unavailable |
| 11. Residency analysis | Observed cold, warm, switching and embedding interference. Two requested cold starts observed as switches |
| 12. Controlled ablations | Passed within the recovery protocol. All 85 follow-up slots exercised their policies and reached terminal outcomes. Historical contrasts are descriptive |
| 13. Verification and selective risk | Measured coverage, selective accuracy, false acceptance and correct-candidate rejection |
| 14. Escalation effectiveness | Measured all primary revisions and offline recovery |
| 15. Paired statistics | Passed. Family-grouped 95% bootstrap intervals and descriptive exact McNemar |
| 16. Pareto and hypotheses | Analysis complete. The joint performance target remains unmet |
| 17. Reproducible benchmark artifacts | Passed. Sealed sources, durable journals, raw exports and offline aggregate provenance |
| 18. Benchmark API and owner isolation | Passed. Live owner 200, other owner 404, anonymous 401. Result digest matched |
| 19. Regression and security | Passed. Final recovery regression passed 169 tests. Lint, format, lock, diff and credential checks passed |
| 20. Documentation and Phase 5B readiness | Recovery and documentation complete. Phase 5B is ready for separate review, with the adverse R6 finding retained |

The recovered journals contain six primary developer submissions, five initial ablation submissions, two fixed-strong diagnostic retries and sixteen development residency submissions. Independent offline score replays matched. The fixed-strong graph initially failed at generation with `provider_error` and later reached verifier abstention. On the current Ollama 0.40.21 provider, the fixed run completed and the fixed-strong graph abstained. The provider did not expose the original failure cause through its sanitized interface. [Development preflight evidence (source reference)](PUBLIC_RELEASE.md#omitted-material)

The two residency sequences completed. Among the four requested cold starts, two began with an empty observed resident set, one began with Qwen 7B resident and one with Qwen 1.5B resident. The primary evaluation uses natural residency and keeps the controlled development measurements separate.

Checkpoint reservations and durable receipts bind every slot to a stable idempotency key. If a transport error leaves submission uncertain, the runner reconciles using that key within the three-POST cap. Measured client latency is unavailable for reconciled rows. The runner keeps the first terminal outcome, including failures and abstentions.

## Primary held-out results

Every denominator is 30. Mean, p50 and p95 use all submissions and include abstentions. Coverage is the share with an answer. Selective accuracy is correctness among those answers.

| Policy | Correct | Incorrect answers | Abstained | Coverage | Selective accuracy | Mean / p50 / p95 (s) | 7B dispatches |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| A · Fixed Qwen 1.5B | 11 | 19 | 0 | 100% | 36.7% | 4.70 / 2.41 / 9.24 | 0 |
| B · Fixed Qwen 7B | 18 | 12 | 0 | 100% | 60.0% | 12.88 / 12.74 / 13.71 | 30 |
| C · Capability | 19 | 11 | 0 | 100% | 63.3% | 11.18 / 12.64 / 19.76 | 0 |
| D · Capability with verification and escalation | 5 | 0 | 25 | 16.7% | 100% | 13.31 / 7.35 / 39.89 | 0 |
| E · Learned with verification and escalation | 5 | 0 | 25 | 16.7% | 100% | 13.06 / 7.38 / 38.59 | 2 |

| Policy | Algebra | Arithmetic | Evidence | Factual | Instruction | Logic | Difficult / easy / medium |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A | 4/5 | 0/5 | 0/5 | 1/5 | 5/5 | 1/5 | 2/6 · 4/12 · 5/12 |
| B | 5/5 | 0/5 | 3/5 | 4/5 | 5/5 | 1/5 | 3/6 · 7/12 · 8/12 |
| C | 5/5 | 5/5 | 1/5 | 1/5 | 5/5 | 2/5 | 3/6 · 9/12 · 7/12 |
| D | 0/5 | 5/5 | 0/5 | 0/5 | 0/5 | 0/5 | 1/6 · 2/12 · 2/12 |
| E | 0/5 | 5/5 | 0/5 | 0/5 | 0/5 | 0/5 | 1/6 · 2/12 · 2/12 |

### Paired statistics and performance hypotheses

The intervals use 10,000 resamples of the six task families. Positive latency reduction favors the challenger. Each row uses 30 correctness and 30 wall-time pairs.

| Contrast | Accuracy difference (pp), 95% CI | Mean latency reduction, 95% CI | 7B dispatch reduction, 95% CI |
| --- | --- | --- | --- |
| D vs B, primary | −43.3 [−90.0, +16.7] | −3.3% [−85.5%, +42.8%] | 100% [100%, 100%] |
| E vs B | −43.3 [−90.0, +16.7] | −1.4% [−87.1%, +43.7%] | 93.3% [80%, 100%] |
| C vs B | +3.3 [−33.3, +46.7] | +13.2% [−14.7%, +39.8%] | 100% [100%, 100%] |
| A vs B | −23.3 [−43.3, −3.3] | +63.5% [+52.5%, +74.6%] | 100% [100%, 100%] |
| E vs D | 0.0 [0.0, 0.0] | +1.8% [−2.2%, +12.2%] | Undefined, D made zero calls |

The primary contrast had five D-only and 18 B-only correct answers. Exact McNemar p = 0.0106 is descriptive because tasks share families. The interval supports the 25% minimum and 50% stretch strong-call reductions. The latency and accuracy thresholds lack supporting paired bounds and both primary point estimates miss their minimum targets. Measured D input plus output tokens summed to 2,994 versus 2,714 for B, a 10.3% increase in the reported counts. The master guide’s 20–40% latency-or-token target was unachieved on either observed proxy for D. The all-task primary Pareto frontier was A and C on overall accuracy, mean wall time and 7B calls. Within-regime frontiers are descriptive because the policies themselves affect which tasks enter cold, warm and switched cohorts. [Full statistics and regime breakdown](../artifacts/phase5a/results-v1/summary.json)

### Verification and escalation

D and E each accepted five correct answers. Each arm rejected 12 candidates scored correct offline and abstained on 25 tasks. The observed false-acceptance rate was 0/5 per arm. The 12 rejections represent 12/17 scorable correct final candidates per arm. Selective accuracy therefore reflects a small, arithmetic-only coverage set. Each arm made five additional-retrieval revisions. No revision turned an incorrect initial candidate into a correct candidate or recovered an accepted correct answer. Calibrated numerical answer confidence and answer ECE were unavailable. The learned predictor's route estimates and verified answer correctness are distinct quantities.

### Resource and computational cost

| Policy | Observed input / output tokens | Cumulative provider load (s) | Cumulative prefill / generation (s) |
| --- | --- | ---: | --- |
| A | 2,557 / 251 | 71.40 | 4.74 / 4.13 |
| B | 2,557 / 157 | 305.63 | 10.23 / 8.04 |
| C | 1,792 / 202 | 115.36 | 2.97 / 2.62 |
| D | 2,650 / 344 | 102.26 | 3.01 / 4.72 |
| E | 2,650 / 329 | 91.87 | 4.26 / 6.18 |

Token observations were 30 input and output for A and B, 25 input and 20 output for C, and 35 input and 25 output for each of D and E. Those counts reflect different workloads, including embedding and symbolic paths. Provider duration is an aggregate across attempts and can overlap other timing measurements. Staging embedded 25 evidence chunks in five calls with 21.39 seconds of summed adapter wall time, recorded separately from end-to-end latency.

The monitor recorded 444 host samples. CPU averaged 35.5% over 443 observations, with p95 at 49.2%. RAM averaged 12.20 GiB and peaked at 13.98 GiB. GPU utilization averaged 3.5% and peaked at 100%. VRAM averaged 1,541 MiB and peaked at 4,123 MiB. GPU temperature ranged up to 72°C. These host-wide proxies include shared activity and the ablation incident. Energy and monetary cost are unavailable.

In the recovered development controls, warm 1.5B loads were 9–10 ms, compared with 4.11 s on the intended cold start. Warm 7B loads were 11–19 ms, compared with 9.35 s on the intended cold start. Observed fast-to-strong loads ranged from 9.46 to 12.10 s and strong-to-fast loads from 6.07 to 6.95 s. The generation jobs after MiniLM each observed an empty resident set and loaded 1.5B in 4.29 s and 7B in 7.69 s. One cold 7B trial took 84.13 s wall time, including 73.34 s of generation. These few observations were collected on the earlier provider version, and the mixed evaluation measured actual residency again on Ollama 0.40.21.

### Ablation incident and limitations

| Arm | Intended intervention | Correct / scheduled | Completed | Abstained | Timeout | Rejected |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| F | Fixed 7B graph pipeline | 0/30 | 0 | 10 | 1 | 19 |
| G | Verification without escalation | 0/20 | 0 | 6 | 0 | 14 |
| H | Inline evidence without retrieval | 0/5 | 0 | 0 | 0 | 5 |
| I | Generation without symbolic input | 3/10 | 4 | 0 | 0 | 6 |
| J | Learned routing without residency input | 0/20 | 0 | 6 | 0 | 14 |

The F timeout had a 55:24 client wall-clock observation. A large clock gap occurred while the request was outstanding. The Ollama dispatch marker remained, and all 58 later ablation slots returned `graph_route_infeasible` without dispatch. The original protocol makes terminal outcomes final. A new controlled wave would require a separate prospective design to avoid treating repeat results as part of the original benchmark. The replay retained all rows and their descriptive comparisons, including endpoint rejection timing. These aggregate ablation differences do not identify the effects of retrieval, symbolic execution, escalation or residency. H produced no executable observations. [Terminal accounting](../artifacts/phase5a/results-v1/accounting.json)

The corpus has 30 synthesized tasks across six families and one held-out family per category. Category effects therefore also reflect family effects. Strict rubric matches, small verifier acceptance counts, serial execution on one Windows laptop, natural residency and a remote database limit generalization. No held-out result was used for fitting, policy selection or threshold adjustment.

### Reproduction and API

The primary and ablation SQLite journals, raw JSONL exports and scored CSV remain under `.runtime/phase5a-test-v1`. The scorer requires both complete journals, reads them in SQLite read-only mode and reconstructs the report twice without sockets or subprocesses. The aggregate API disclosed benchmark `redacted-id` to the designated authenticated owner. The second owner received 404 and the anonymous client received 401. The response digest matched the offline summary and the default authorization denied learned routing to all three checked principals. [API evidence (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Frozen protocol](../artifacts/phase5a/results-v1/protocol.json)

The first regression attempt stopped after the stale marker was detected. The replacement Ollama process was verified newer than the marker and reported an empty resident set before the marker was cleared. The recovered consolidated live run passed 163 tests in 354.33 seconds with zero failures and zero skips. It emitted six scikit-learn optimizer warnings and one Starlette test-client deprecation warning. Ruff lint and formatting, the offline dependency lock check and the Git diff check passed. The credential scan found zero matches across 32 files and the 14 model payloads still matched their original checksums. [Live regression (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Security evidence](../artifacts/phase5a/results-v1/security.json) · [Result checksums](../artifacts/phase5a/results-v1/SHA256SUMS)

## Prospective ablation recovery

The Git checkpoint contains the aggregate evidence, protocol seals, checksum manifests and replay tooling. The owner-scoped runtime publications, label-free execution projections, raw held-out journals and exports, and per-task scores stay under the ignored `.runtime/` directory. Exact offline replay requires the retained private journals and the authorized scorer's corpus access. The two-byte interrupted regression log is retained because the immutable original result manifest addresses it.

Windows Kernel-Power recorded entry into Modern Standby at 06:26:22.781 UTC due to idle timeout and exit at 07:22:05.066 UTC due to keyboard input. The F request entered generation at 06:26:44.854 UTC. Its graph recorded timeout without a generation completion event, and the dispatch marker remained afterward. This establishes Modern Standby as the source of the long clock gap and the retained marker as the blocker for the subsequent graph submissions. Provider-side execution or termination of the interrupted request could not be confirmed from the original records. [Incident evidence (source reference)](PUBLIC_RELEASE.md#omitted-material)

Recovery v1 was sealed under `60cbf732d9fcd25b54fa92e6161d7146c3d9a98d08c20efda8d41332ff4d90ae` after the original primary analysis. The recovery runs only the original 85 F–J assignments, uses the same provider version and model identities, and has its own journal and request keys. The runner requests Windows system-awake state, checks for clock gaps between transport operations, waits for dispatch markers to clear naturally, and stops the wave at an infrastructure guard failure or a terminal outcome requiring review. On resume, a durable receipt is polled by its original graph identifier, and settled outcomes remain final. The focused suite verified 15 recovery and benchmark checks. [Prospective protocol](PHASE_5A_ABLATION_RECOVERY_PROTOCOL.md) · [Machine-readable seal](../artifacts/phase5a/ablation-recovery-v1/recovery.json)

All 85 requests compiled before dispatch. The recovery journal holds exactly 85 submissions with 15 completed answers and 70 abstentions. Four completed answers were correct and eleven were incorrect. There were zero failures, timeouts, pre-dispatch rejections or submission retries. The 70 recorded verification decisions retained unset numerical reliability. The original outcomes and primary hypothesis assessment remain in the original artifacts.

| Recovery policy | Correct / submitted | Completed | Abstained | Mean / p50 / p95 (s) | 7B calls |
| --- | ---: | ---: | ---: | --- | ---: |
| F · Fixed 7B graph pipeline | 0/30 | 0 | 30 | 21.62 / 21.33 / 28.88 | 30 |
| G · Verification without escalation | 0/20 | 0 | 20 | 17.38 / 15.80 / 28.55 | 0 |
| H · Inline evidence without retrieval | 0/5 | 5 | 0 | 7.66 / 7.66 / 7.81 | 0 |
| I · Generation without symbolic input | 4/10 | 10 | 0 | 12.53 / 13.84 / 18.78 | 0 |
| J · Learned routing without residency input | 0/20 | 0 | 20 | 19.49 / 12.09 / 46.99 | 0 |

On the five evidence pairs collected in the same wave, F and G both abstained on every task. G used zero 7B calls to F’s five and had 2.18 s lower mean wall time, an observed reduction of 7.5%. This cohort contains one family and natural residency, so a family-bootstrap interval is unavailable. F rejected 15 final candidates that scored correct offline, G rejected seven and J rejected seven. J revised five retrieval graphs without recovering an accepted correct answer.

| Contrast | Matched tasks | Accuracy difference | Interpretation |
| --- | ---: | --- | --- |
| D versus F | 30 | +16.7 pp [0, +50] | Full verified system versus fixed 7B pipeline. D used zero 7B calls to F’s 30. |
| G versus C | 15 | −53.3 pp [−100, −20] | Non-evidence pairs with the same observed initial generation model. |
| D versus G | 20 | 0 pp [0, 0] | Escalation-enabled versus disabled. Both produced zero correct final answers on this subset. |
| C versus H | 5 | +20 pp | Retrieval versus inline evidence. One family, so no grouped interval. |
| C versus I | 10 | +60 pp [+20, +100] | Typed symbolic route versus generation. Two families. |
| E versus J | 20 | 0 pp [0, 0] | Residency input enabled versus disabled. Neither produced a correct final answer on this subset. |

The historical reference comparisons use task-paired correctness across waves. Wall-time effects are reported only for the same-wave G versus F contrast. The recovery uses repeated tasks, one host and one provider build. Natural residency and elapsed time between the primary and recovery waves limit comparability, and the few families limit statistical precision. These results support engineering comparisons within the measured setup. They do not establish causal effects or independent held-out generalization. [Recovery summary and intervals](../artifacts/phase5a/ablation-recovery-v1/summary.json)

Two offline recovery replays matched with sockets and subprocesses blocked. The original published files, private journals and model payloads matched all 33 checksum entries. The recovered original API publication returned 200 for the owner, 404 for the other owner and 401 anonymously, with the original result digest. The capability champion remained the default. The final consolidated regression passed 169 tests in 416.08 seconds, with zero failures, zero skips and seven warnings. The credential scan returned zero known matches and both recovery checksum manifests verified. Phase 5B is ready for separate review. R6's original adverse result remains open for performance acceptance. [API compatibility (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Regression log (source reference)](PUBLIC_RELEASE.md#omitted-material) · [Integrity evidence](../artifacts/phase5a/ablation-recovery-v1/integrity.json) · [Recovery checksums](../artifacts/phase5a/ablation-recovery-v1/SHA256SUMS)
