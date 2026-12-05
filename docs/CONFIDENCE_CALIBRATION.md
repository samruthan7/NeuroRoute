# Phase 2C route correctness calibration

The target is operational success under the frozen primary rubric for a registered Qwen route, including an execution failure as a negative. The classifier output is a raw probability estimate. The sigmoid output is a candidate calibrated probability for the same target. The utility margin measures how close the top two predicted Pareto candidates are under the selected weights. It has utility units and is nullable when there is no runner-up or the policy uses capability priority. Post-execution answer confidence and answer abstention belong to Phase 4.

## Cross-fitting

Phase 2B selected a lexical gradient boosting classifier and fitted it on 180 rows from 90 training tasks and 18 source families. Each Phase 2C outer GroupKFold fit clones that classifier and refits its preprocessing and model on the outer training families. Every outer holdback prediction comes from a model that excluded its family. Inside each outer fit, another four grouped folds produce out-of-fold logits for fitting that fold's sigmoid. The outer holdback evaluates that complete pipeline. The final sigmoid fits the 180 outer out-of-fold logits and transforms the frozen classifier's predictions on 60 rows from the six validation families.

The map is regularized logistic regression on clipped logits with C = 1 and clipping at 0.000001 and 0.999999. A fold needs both labels to fit the base classifier. A sigmoid needs at least 20 rows and five of each label. Training support is 61 positive and 119 negative. Validation support is 18 positive and 42 negative, nine and 21 per route. Isotonic regression was omitted because 18 training families, six reused validation families and repeated scores give limited independent support for fitting a flexible step function.

## Metrics and selection

The primary rule retains the raw estimate unless the sigmoid improves both Brier score and log loss on validation. Four equal-width bins illustrate coarse reliability under sparse support. Empty bins are excluded from ECE and shown with zero counts. ECE is particularly sensitive to boundary crossings and bin count in this sample.

| Population | Method | Brier | Log loss | ECE | Counts from low to high probability |
| --- | --- | ---: | ---: | ---: | --- |
| Nested training | Raw | 0.2174 | 0.6429 | 0.1093 | 76, 76, 24, 4 |
| Nested training | Sigmoid | 0.2369 | 0.6686 | 0.0424 | 0, 170, 10, 0 |
| Validation | Raw | 0.1817 | 0.5390 | 0.0469 | 10, 40, 10, 0 |
| Validation | Sigmoid | 0.1918 | 0.5688 | 0.0468 | 10, 50, 0, 0 |
| Validation fast | Raw | 0.1701 | 0.5149 | 0.1136 | 5, 20, 5, 0 |
| Validation fast | Sigmoid | 0.1865 | 0.5577 | 0.0468 | 5, 25, 0, 0 |
| Validation strong | Raw | 0.1934 | 0.5632 | 0.0626 | 5, 20, 5, 0 |
| Validation strong | Sigmoid | 0.1971 | 0.5798 | 0.0468 | 5, 25, 0, 0 |

Validation probabilities for the two Qwen routes are identical for every matched task. The pooled raw estimates range from 0.1285 to 0.6418 with a median of 0.2769. The sigmoid compresses them to 0.2362 through 0.4911 with a median of 0.3232. It worsens both proper scores in nested training and in reused validation, so Phase 2C retains the raw estimates. They carry no claim of reliable calibration. Fold-local fitting protects against direct leakage into calibration predictions. The pipeline family and its settings had already been selected using these development data, so both nested and validation metrics retain selection bias. The six validation families, paired routes and sparse bins preclude precise reliability claims.

[Metrics, probability quantiles and bin counts](../artifacts/phase2c/v1/calibration.json) · [Pooled reliability diagram](../artifacts/phase2c/v1/reliability-validation.svg) · [Fast route](../artifacts/phase2c/v1/reliability-validation-qwen-fast.svg) · [Strong route](../artifacts/phase2c/v1/reliability-validation-qwen-strong.svg) · [Grouped out-of-fold predictions](../artifacts/phase2c/v1/grouped-oof.csv)

## Symbolic reliability

The typed operation contract and bounded grammar determine eligibility before selection. Eligible requests produced 20 successes in 20 training executions and five in five validation executions. For predicted utility, a uniform Beta(1,1) prior and training-only Bernoulli outcomes give the posterior mean 21/22 = 0.9545. The illustrative central interval of the Beta(21,1) posterior is 0.839 to 0.999 under exchangeable, conditionally independent observations. Related tasks and operation coverage limit that assumption and the interval can overstate precision. No binary classifier was fitted for the single-class symbolic sample. The capability policy can prioritize eligible SymPy regardless of this estimate. Actual mathematical verification requires a separate post-execution check in Phase 4.

[Routing configuration and training provenance](../artifacts/phase2c/v1/policy-config.json)
