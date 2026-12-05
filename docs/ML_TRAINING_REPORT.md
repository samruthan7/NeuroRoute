# Phase 2B supervised training

The CLI fits all estimators on 18 frozen training families. Four deterministic GroupKFold splits keep every outcome and controlled probe from the same family together. Encoding, imputation, scaling and PCA are fitted inside each fold. Group assignments, candidate parameters and fold scores are exported. Final fitted preprocessing is refit with its model on the same training split. The six frozen validation families support development model selection.

## Search and selection

The correctness label is primary-rubric success for an eligible Qwen route. An execution failure contributes zero operational successes and keeps its original failure status and missing answer label. The route-prior baseline uses add-one smoothing. Regularized logistic regression with the liblinear solver searches C = 0.1 and 1 with unweighted and balanced classes. The random forest searches depth 2 and 4 and the same class-weight options, using 80 trees and minimum leaf size 5. Gradient boosting uses 50 estimators at learning rate 0.05 and depth 1 or 2. Semantic and combined variants cross each setting with PCA dimension 2 or 4. CV minimizes log loss. Balanced weights are evaluated through the grid. The fit uses the original training rows.

Latency targets completed run wall time in milliseconds. A route-and-residency median baseline falls back to its route median and then global median. Ridge searches alpha 1, 10 and 100. Random forest and gradient boosting use the regression counterparts of the same bounded tree settings without class weights. CV minimizes MAE. Predictions are bounded below by zero. The completed-only timing estimate covers central latency among completed calls. Failure duration, timeout risk and tail quantiles remain unavailable.

For each task, select the simplest fitted validation candidate within 0.01 log loss or 50 ms MAE of the best fitted candidate, respectively. Lexical costs less to extract and takes precedence when competitive, followed by semantic and combined. Within a feature family, linear models precede boosting and forests. The empirical baseline remains an explicit comparison. These fixed tolerances apply only to development model selection. Paired validation-family bootstrap intervals use 1,000 draws with replacement. The intervals describe dispersion on six observed families and do not correct model-selection optimism.

## Reproduction and inference

```powershell
uv sync --locked
uv run --locked python -m ml.collect.phase2a --full-development
uv run --locked python -m benchmarks.runner.phase2b
uv run --locked python -m ml.train.phase2b --output .runtime/phase2b-reproduction-v1
```

The probe runner and collector use the same checkout guard and the normal serial API. On a checkout with the completed exports, training runs offline and writes to a new path. It records dependency versions, hardware, dataset and execution configuration digests, task IDs, CV fold assignments, training times and model artifact checksums. Compare candidate metrics and predictions within relative tolerance 1e-10 and absolute tolerance 1e-8 in the same locked runtime. Timing observations and platform details may vary.

Use `load_local` with the expected SHA-256 from a trusted local training record and `infer` with a validated feature request. The loader resolves a fixed model filename inside the versioned artifact directory. Model files can execute code when deserialized, so use artifacts from this local training command with independently trusted checksums. The CLI checks that serialized and fitted predictions agree on validation.

## Model cards and results

The results and limitations for each selected pipeline are in the Phase 2B report. The comparison JSON contains validation class support, unsmoothed classification metrics, confusion matrices, per-route and per-category results, and conditional latency errors. Undefined metrics are represented as null. Feature importance includes logistic coefficients and task-block permutation analyses. These describe predictive association under this development distribution. Correlated features and grouped prompts limit interpretation.
