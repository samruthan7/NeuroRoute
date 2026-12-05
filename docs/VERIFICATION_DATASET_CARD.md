# Verification development dataset v1

The replay reads the frozen development task file and recorded development route outcomes. It checks matching IDs, category, split and family, rejects duplicate task-route records and checks that no family crosses the source splits. The held-out task file and its labels are outside the replay.

There are 238 completed Qwen answers across 120 tasks and 24 families. Two Qwen routes without completed answers are outside the conditional answer-reliability target. The replay joins the recorded correctness target after feature construction. It stores source run IDs and SHA-256 answer references alongside the projected features. The recorded source rows retain the actual answers. No constructed errors enter the development training data. Structured fault fixtures are kept in automated tests.

The real arithmetic verifier produced 9 verified, 20 contradicted and 1 unsupported finding. The remaining 208 answers had no arithmetic contract. Coverage is limited to exact arithmetic. Evidence support, contradictions, malformed structured answers and verifier failures lack a development training panel.

The grouped comparison uses five family-disjoint folds with seed 42. Preprocessing is fit within each training fold. Pooled development estimates reuse both original development portions and support research only. The [dataset (source reference)](PUBLIC_RELEASE.md#omitted-material) and [comparison manifest](../artifacts/phase4/v1/reliability-comparison.json) record the reproducibility inputs, software, model parameters and metrics.

## Rejection audit

The versioned rejection audit covers all 238 recorded completed answers. The frozen correctness label is used only to evaluate decisions. All 70 rubric-correct rejected answers lacked applicable verification under the original policy. Two earlier generation failures are outside the completed-answer cohort. The synthetic NLI challenge panel is separate from the recorded answer cohort. [Rejection audit](../artifacts/phase4/v2/rejection-audit.json)

## Phase 4 restoration and evaluation

The frozen paired panel reuses ten development tasks and adds two constructed fixtures. It keeps task-level outputs, versioned rubric, ordering and runtime model configuration. [Frozen manifest](../artifacts/phase4/paired-comparison-v1/manifest.json)
