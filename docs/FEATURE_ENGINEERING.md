# Phase 2B feature engineering

The offline CLI uses the `phase2b-features-v1` contract. A feature request contains the prompt text, a registered Qwen route, the context limit, requested budget and optionally a residency snapshot, queue depth or 384-dimensional MiniLM vector. The extractor accepts this narrow input independently of any outcome. The feature schema artifact describes each accepted field.

| Block | Inputs and extraction | Used for |
| --- | --- | --- |
| Lexical, 12 scalars | Unicode characters, word regex matches, UTF-8 bytes divided by four and rounded up, punctuation/newline-delimited sentences, digit fraction, math operators, equals signs, structured punctuation/terms, instruction terms, evidence characters before the corpus question delimiter, and citation and exact-format indicators | Correctness and latency |
| Route, 4 inputs | Registered route ID, nominal parameter count in billions, context limit and configured output limit. Both routes share the Qwen family and generation capability, so neither constant adds a predictor column | Correctness and latency |
| State, 3 inputs | Candidate residency state derived from the observed model list, requested deadline in milliseconds and nullable queue depth. Warm means the target is present, cold means no models are present and switch means another model is present | Latency |
| Semantic, 384 raw coordinates | A real MiniLM vector derived from the same prompt text. PCA uses two or four components and is fitted in each training fold | Correctness ablations |

Category, family and difficulty come from the frozen manifest. Family drives grouping and category supports reporting. The estimator input has no answer key, generated text, label, actual token count, observed run duration or stop reason. Training logs use `resident_before` from the first attempt immediately before generation dispatch. Queue depth had no recorded pre-dispatch observation and stays missing. Queue duration is measured separately. Residency is a latency covariate. The primary experiments used fixed context, temperature, seed and output limit. Other budgets and configurations are outside the observed support.

The preprocessing pipeline one-hot encodes route and, for latency, residency. Numeric columns use median imputation with missingness indicators where fitted and standard scaling. Unknown residency has a distinct input value and unseen categorical levels receive the encoder's all-zero representation. A selected semantic pipeline requires a valid MiniLM vector. A lexical pipeline can score a request without one. Exact fitted dimensions and parameter settings are in the model comparison artifact.

## Symbolic capability

The development corpus includes an authored typed symbolic request on eligible tasks. The capability check accepts a registered operation and bounded expression using the worker grammar. It conservatively bounds polynomial degree before conversion. Actual evaluation remains in the isolated SymPy worker. The policy requires structured input. It supplies eligibility separately from an unavailable correctness probability.

## Timing and cost

Run wall time includes the service and database path. Phase 2A's controlled probes on one validation family are reserved for a distinct diagnostic. Phase 2B adds training-only probes with short and long prompts. Provider load, prefill, generation and queue measurements are retained separately. Cold probes include the explicit unload in run wall time. Confirmed before-dispatch residency is used in models. Intended labels and actual conditions are both retained in the probe evidence.

The `parameter-token-budget-v1` proxy is nominal parameter billions multiplied by the sum of estimated input tokens and the configured output cap, divided by 1.5 times (512 + 256). The denominator represents the reference route and budget. This is a dimensionless demand indicator. It uses a coarse token estimate and treats a parameter-token uniformly across prefill and generation. Local Ollama has zero direct per-token API charge. Measured latency and actual tokens are separate telemetry. Per-request energy, GPU memory attribution and the full monetary cost of running the machine are unavailable.

MiniLM overhead is measured using matched Qwen prompts immediately before and after a single embedding request. The measurement retains Ollama residency and load, end-to-end service wall time for each run, and collector time for the embedding call. The lexical timing measures extraction from an already constructed feature input. Batch embeddings were used to build offline features and have separate timings. Any future combined online evaluation must include embedding and induced reload time.
