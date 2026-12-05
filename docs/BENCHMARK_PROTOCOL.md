# Phase 5A benchmark protocol draft

**Status:** Draft. Require a successful development preflight, sealed configurations and a verified execution/scoring boundary before any held-out inference.

## Population and policies

Use every test assignment in `neuroroute-150-v1`, pairing the same 30 tasks across five policies. The metadata audit found six disjoint held-out families. Retain original category, family and difficulty definitions and score with `phase2a-rubric-v1`.

| Arm | Initial routing | Verification | Automatic escalation |
| --- | --- | --- | --- |
| A | Fixed Qwen2.5 1.5B | Disabled | Disabled |
| B | Fixed Qwen2.5 7B | Disabled | Disabled |
| C | Capability | Disabled | Disabled |
| D | Capability | Enabled | Enabled where applicable |
| E | Existing learned predictor | Enabled | Enabled where applicable |

### Additional comparisons

The five primary labels and the D versus B comparison remain fixed. F is a separate fixed-7B graph pipeline. It uses the same registered evidence retrieval and conservative verification on applicable inputs, with automatic escalation disabled and no symbolic route override. F versus D is a system comparison. On evidence tasks, F versus G compares the forced strong route against capability selection under matched retrieval and verification.

| Arm | Intervention | Comparison and eligible subset |
| --- | --- | --- |
| F | Fix generation to Qwen 7B in the verification pipeline | Compare with G on evidence tasks, with D for the system comparison |
| G | Disable automatic escalation and preserve verification and the original reserves | Compare with D on evidence tasks and applicable development revision fixtures |
| H | Bypass retrieval and supply the original inline passage | Compare with C on evidence tasks |
| I | Remove typed symbolic input and use capability-selected generation | Compare with C on tasks that carry that input |
| J | Suppress residency as a learned selection input while preserving actual runtime observation and telemetry | Compare with E for generation-dependent tasks |

For verification in isolation, compare G against C where both construct the same initial generation path without a retrieval-dependent prompt transformation. For graph behavior against a fixed pipeline, report the complete D/F comparison separately from the controlled component comparisons. D versus E isolates the requested routing-mode change where the initial selection is eligible in both arms. Keep constructed development revision fixtures separate from held-out results.

Use equal source material in fixed and adaptive request packaging. Keep capability as the serving default. Run the learned arm under the temporary loopback process allowlist for the existing development principal. Probe unrelated owners during execution and confirm normal authorization after teardown. Preserve semantic acceptance as disabled and numerical post-answer reliability as unset.

Fixed arms receive the original inline source passage. Retrieval arms index the same five labelled spans as distinct chunks so source text beyond the serving prompt's 200-character chunk excerpt remains eligible for retrieval. They receive the original question and answer-format instruction. All arms must return the citation text required by the frozen rubric. Keep embedding work during ingestion as a separately reported setup cost.

The Phase 4 starting configuration is 120 seconds, 256 initial output tokens per generation, and 304 total graph output tokens. Reserve 32 tokens for eligible evidence revisions and 48 for eligible larger-model revisions. Retain up to 12 graph attempts, two verification attempts and one graph revision. Use temperature 0, seed 42, context 2048 and one Ollama worker. Pin the observed provider digests and effective settings in the frozen manifest.

## Comparisons and metrics

The primary comparison is D against B. Report E against B and the remaining contrasts separately. Use overall correctness across all scheduled slots and count every dispatch of the strong model, including bounded graph retries. Measure end-to-end wall time and report contributor timings without adding potentially overlapping durations. Separate selective accuracy, coverage, and successful-execution latency. Treat any missing latency as unavailable and disclose the paired denominator.

Assess the three original minimum hypotheses jointly. Mean latency and strong-model invocations must decrease by at least 20% and 25% respectively, and overall accuracy may decline by at most five percentage points. The stretch targets are 40–50% lower mean latency, at least 50% fewer strong-model invocations and at most two points of accuracy loss. The master guide describes a broader 20–40% latency or token goal. The implementation plan specifies the stricter three-target acceptance rule. Answer ECE requires a validated numerical reliability signal.

Use paired observations and percentile bootstrap resampling of entire task families with seed 20261201 and 10,000 draws. Express accuracy as the challenger-minus-baseline difference and relative reductions as (baseline minus challenger) divided by baseline. Keep exact task-level McNemar results descriptive because tasks within each family are dependent. Six families limit inference about new families.

## Conditions before freeze

Seal the prompt templates, runtime model digests, scorer source, task-independent request construction, source hashes, exact task order, ablation matrix, residency methodology and failure/retry rules. Confirm critical feasibility on development tasks. The existing Phase 4 runner performs inline scoring and must be replaced for held-out execution. Its fixed-arm and graph prompt packaging also needs a comparable-context review.

The primary wave uses one serialized, counterbalanced sequence and natural residency. Use seed 20261201 to shuffle sorted task IDs and rotate the first policy every task. Run the ablation wave after the primary wave, rotating F through J in the same task order and skipping ineligible slots. Analyze G versus C on non-evidence generation tasks. F versus G uses evidence tasks. Compare D versus G on the scheduled common subset. H requires inline evidence, I requires typed symbolic input, and J requires a generation-dependent path.

The two development residency sequences in `phase5a_residency.py` cover cold and warm starts, both switching directions and embedding interference. A requested cold start enters the cold cohort only if the observed resident set is empty before dispatch. Keep successful but mismatched transitions in their observed cohorts. Distinguish the separately collected development observations from the held-out wave. Report five-second host-wide CPU, RAM, GPU utilization, VRAM and GPU temperature samples independently of adapter usage, and report unavailable energy or monetary values as null.

The isolated projector checks held-out corpus provenance only after sealing and passes only typed execution fields to the serving and runner processes. Offline scoring opens answer keys only when both journals contain every scheduled terminal slot. It will separately preserve initial and revised candidate correctness, rejection and false acceptance, which revisions recovered accepted correct answers, and template and configuration provenance. A provider invocation is a generation request dispatched by the adapter after its execution gate. Provider acceptance and physical execution after a transport failure may be unknown.

Submission reconciliation uses the same idempotency key after transport errors or HTTP 500, 502, 503 or 504, up to three total POST requests including interrupted attempts. Preserve each request and uncertain observation in the checkpoint. Once the API has returned a durable run identifier, resume by polling that identifier. Read-only fetches may be attempted up to three times per read. Exhausted reconciliation stops the wave for targeted diagnosis. Terminal outcomes, including provider failures, are final. Client-observed latency is unavailable for reconciled rows.

Publish aggregate evidence through owner-scoped authenticated access. Keep raw prompts, candidate outputs and labels outside the benchmark API.

## Reproduction

```powershell
.venv/Scripts/python.exe -m benchmarks.runner.phase5a_preflight artifacts/phase5a/preflight-v2/evidence.json
.venv/Scripts/python.exe -m benchmarks.runner.phase5a_live .runtime/phase5a-test-v1 --seal-with artifacts/phase5a/preflight-v2/evidence.json
.venv/Scripts/python.exe -m benchmarks.runner.phase5a_live .runtime/phase5a-test-v1
.venv/Scripts/python.exe -m ml.evaluate.phase5a_report .runtime/phase5a-test-v1
```

The test execution command resumes both journals in the same directory. The scorer replays the analysis twice offline and requires identical results. The protocol records eligibility rules before projection. Use the two resulting manifests to account for each submitted slot and keep the source journals and execution inputs private.
