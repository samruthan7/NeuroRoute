# Phase 2C offline routing policy

The policy consumes a typed request with a prompt, availability, caller-supported routes, a typed symbolic request where applicable, residency and optional budget constraints. It returns a versioned selection or a pre-execution abstention with candidate records and reason codes. It has no provider dispatch. Default Qwen features are CPU lexical scalars and registered route metadata. MiniLM remains available via its existing adapter.

## Optimization

For a feasible candidate with complete evidence, utility is

```text
alpha * correctness − beta * predicted_ms / 1835.9268 − gamma * compute / 1210.25
```

The latency scale is the median completed primary training wall time in milliseconds. The compute scale is the median candidate proxy from the 180 primary Qwen training rows. The proxy multiplies nominal parameter billions by the sum of UTF-8 byte-based estimated input tokens and configured maximum output tokens. SymPy uses zero LLM parameter-token units and its measured wall time contributes to latency. CPU compute, energy, and full monetary cost are unavailable. The penalty on latency represents time, including loading and queue. The compute penalty represents model demand. They can correlate, so a cost-off variant quantifies the effect of the extra penalty.

| Profile | Alpha | Beta | Gamma |
| --- | ---: | ---: | ---: |
| Accuracy-first | 1 | 0 | 0 |
| Balanced | 1 | 0.12 | 0.06 |
| Latency-first | 1 | 0.45 | 0.03 |
| Resource-efficient | 1 | 0.08 | 0.30 |

Dominance compares higher predicted correctness, lower latency and lower compute independently. Equal objective vectors remain on the frontier. The optimizer sorts frontier routes by utility, then higher predicted correctness, lower latency, lower compute and registry order (SymPy, Qwen 1.5B, Qwen 7B). The route-selection margin is the top-two gap on the frontier, expressed in utility units. The capability default uses registry priority among feasible, eligible routes. The hybrid variant gives eligible, feasible SymPy priority and optimizes among the Qwen routes otherwise. The hybrid could replace the capability default only with full coverage, at least matching correctness, at least 10% lower average predicted latency and no higher average compute. The bounded comparisons apply only to the six development families.

## Feasibility and missing evidence

Allow-listed types, supplied availability, supported task capabilities, and bounded symbolic grammar determine hard eligibility. The output token cap on Qwen is an execution configuration. The caller integrating this policy must enforce that cap alongside runtime deadlines. The symbolic worker has a typed output and consumes no LLM output tokens. Correctness at a changed Qwen cap is unavailable, so a policy requiring probability evidence abstains unless another eligible route has support. The capability policy can still choose a registered component under the specified cap. A requested minimum correctness disables fallbacks that lack probability evidence.

Budget latency is the larger of the central prediction and the largest completed training wall time for the route and condition when at least five observations exist. Otherwise it uses the route maximum. A supplied queue estimate is added to the historical envelope as a guard. The core hybrid estimate replaces its historical queue baseline with the supplied queue estimate, and learned/empirical predictions add only excess estimated queue time. Sparse and unknown states use the slowest measured training-condition median for the central empirical estimate. This heuristic is derived from completed observations and neither a latency quantile nor a guarantee. Queue waiting and residency changes between decision and dispatch can invalidate it.

The default capability policy makes its fallback behavior explicit. The optimizer can abstain if evidence is missing or the estimated budgets fail. Its explicit capability fallback can choose without complete objectives only when all supplied constraints are satisfied. Unknown residency has a reason code, and missing budget evidence yields an unverifiable code. Out-of-distribution detection beyond registered configuration support is unverified and no general OOD score is emitted.

## Loading and replay

Use the recorded Phase 2B model-card SHA-256 for the raw classifier, and independently trusted Phase 2C checksums and configuration for the optional sigmoid and warm pipeline. The local loaders verify checksums before deserialization. Treat joblib files as executable artifacts and trust their origin. From the locked checkout:

```powershell
uv run --locked python -m ml.evaluate.phase2c --output .runtime/phase2c-reproduction-v1
```

The output directory must be new or empty. The artifact set includes predictions, metrics, plots, configurations, and checksums. Overhead is timed anew, so its contents and its checksum vary. The replay scores selections using the frozen primary outcomes.

[Configuration](../artifacts/phase2c/v1/policy-config.json) · [Structured decision examples](../artifacts/phase2c/v1/decision-examples.json) · [Development input hashes](../artifacts/phase2c/v1/manifest.json) · [Artifact checksums](../artifacts/phase2c/v1/SHA256SUMS)
