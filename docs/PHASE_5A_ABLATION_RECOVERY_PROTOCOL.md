# Phase 5A ablation recovery protocol v1

This prospective follow-up was designed after the original primary scores became available. It repeats the 85 ablation assignments on the same tasks and is not an independent held-out evaluation. Retain the original journals, statistics and acceptance finding.

Use the original F fixed-strong pipeline (30), G verification without escalation (20), H inline evidence (5), I generation without symbolic input (10), and J learned routing without residency input (20). Copy the full original ablation order, request-construction rules, model digests, settings, execution projection digest and owner-scoped document identities into the sealed configuration. Launch no A–E submissions. The recovered wave is serialized, with natural residency.

Check the model and original evidence manifests before sealing and at each session. Require the intended Ollama version, model digests and settings, a ready restricted database, temporary access limited to the evaluation principal, successful no-inference compilation of the 85 requests, and absence of a persistent dispatch marker. Use Windows' temporary system-awake request for the session. This request does not prevent forced or externally initiated suspension.

Check wall and monotonic clock samples at transport boundaries. An elapsed gap over 30 seconds or wall/monotonic disagreement over 30 seconds stops the session. Preserve any terminal receipt already durable and leave an unresolved reservation pending. Before new submissions, verify readiness and wait at most 15 seconds for the provider marker to clear naturally. An unresolved marker stops the wave. The runner never removes it. Follow the documented provider recovery only after confirming the previous provider execution is no longer active.

Bind the new journal to this seal and use distinct stable request keys. Reconcile an uncertain POST with the same key under the original three-POST bound. An accepted receipt resumes via read-only polling. Finished outcomes remain final, including abstentions, incorrect outputs and failures. The first failure, timeout, cancellation, pre-dispatch rejection or infrastructure guard failure stops the session for diagnosis. A new session can continue outstanding or unsubmitted slots after recovery checks. Reconciled rows have unavailable client wall time. Stop if infrastructure cannot support the remaining wave.

Use the original rubric. Score offline only after all 85 terminal outcomes are durable. For G versus F, pair the five evidence tasks within the recovery wave. Report no grouped interval for a single family. For historical references, use D versus F for the pipeline, G versus C for non-evidence tasks with the same observed initial generation model, D versus G for escalation, C versus H for retrieval, C versus I for symbolic input and E versus J for residency. Pair by task and report descriptive accuracy and strong-dispatch contrasts with 10,000 family bootstrap draws (seed 20261201) where at least two families support resampling. Exclude historical cross-wave wall-time differences from effect estimates. Disclose task reuse, natural residency, provider identity and time-of-execution differences. No cross-wave contrast identifies a causal effect.

Gate 12 requires all 85 terminal records and no systemic infrastructure failures that prevent a policy from exercising its assigned work. Report legitimate serving outcomes as observed. Gate 20 assesses engineering readiness after confirming original and follow-up checksums, offline reproduction, API compatibility, final regression and the original adverse R6 result. Phase 5B still requires separate review.

```powershell
.venv/Scripts/python.exe -m benchmarks.runner.phase5a_recovery .runtime/phase5a-ablation-recovery-v1 --seal
.venv/Scripts/python.exe -m benchmarks.runner.phase5a_recovery .runtime/phase5a-ablation-recovery-v1
.venv/Scripts/python.exe -m ml.evaluate.phase5a_recovery .runtime/phase5a-ablation-recovery-v1
```
