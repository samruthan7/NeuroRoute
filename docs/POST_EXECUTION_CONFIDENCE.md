# Post-execution reliability

The serving policy uses structured verification findings and leaves answer reliability null. The capability policy still chooses the initial generation route. Route success remains a pre-execution estimate with independent provenance.

| Runtime field | Availability |
| --- | --- |
| `revision` | Current graph revision. Each decision sees only the current attempt. |
| `answer_length` | Character count of the current output. |
| `route_id` | Current Qwen component when the graph includes generation. |
| `route_success_estimate` | Nullable slot for a pre-execution estimate. The graph verifier currently leaves it unavailable. |
| `truncated` | True for a provider length stop, false for another known stop reason and null for a missing signal. |
| `findings` | Versioned per-check findings with status, rationale, evidence references and wall time. |

The offline replay projects four fields into the challenger models. They are route identity, answer length, truncation state and arithmetic verification status. Labels, task IDs, answer hashes, source run IDs, categories and family identities never enter the model feature vector. Family is used for grouping. Category is used for reporting.

The grouped raw predictions are exploratory, with calibration-bin counts and no post-hoc calibrator. The research metrics use a conventional 0.5 decision threshold. The serving policy uses deterministic eligibility and findings, with no probability threshold or learned model.

```powershell
uv run --locked python -m ml.evaluate.phase4_verification
```

## Continuation evaluation

Grouped out-of-fold empirical, logistic, forest and boosting predictions now have recorded risk–coverage curves. At a minimum coverage of 30%, the best observed accepted-answer accuracy among the challengers was 53.6% at 46.2% coverage. This is a descriptive sweep of reused development data. Answer reliability remains unset. [Grouped metrics and curves](../artifacts/phase4/v2/exact-presentation-coverage.json)

## Phase 4 restoration and evaluation

The final paired development panel measured 2 verified acceptances from 12 capability-verification cases. Both matched the rubric. Four discarded candidates also matched the rubric and overall accuracy remained 16.7%. Numerical reliability remains null. [Paired metrics](../artifacts/phase4/paired-comparison-v1/metrics.json)
