# Champion and challenger

| Mode | Executed policy | Comparison |
| --- | --- | --- |
| capability | Capability priority, the default | Registered symbolic, fast, then strong among feasible candidates |
| learned | Phase 2C Pareto optimizer | Explicit opt-in by an allow-listed owner |
| shadow | Capability priority | Independently optimizes a second decision from the same runtime snapshot and estimates |
| fixed-fast | Qwen2.5 1.5B | Restricts candidates to qwen-fast |
| fixed-strong | Qwen2.5 7B | Restricts candidates to qwen-strong |

A deployment enables direct learned execution by setting ROUTING_EXPERIMENTAL_OWNERS to a JSON array of authenticated owner UUIDs. An omitted list denies direct learned selection to all owners. The public request contract has no owner override. Shadow runs only the champion component. A missing model or failed prediction can leave a valid champion decision and a structured shadow error.

The shared CPU lexical feature extraction and candidate predictions run once per decision snapshot. Shadow-only overhead measures the second optimization and validation. The optimizer uses raw correctness, the selected empirical/hybrid latency estimator and the registered compute proxy. Symbolic estimates use the Phase 2C training-only prior. A Qwen token cap below 256 hides its raw correctness estimate. A changed installed model digest or generation configuration invalidates the associated learned estimates. This can leave the capability policy available.

The comparison records agreement by selected route, including abstention. Per-policy feasibility, utility and score evidence is available in decision records. Live differences require two explicitly executed comparable runs. Shadow estimates support no claim about unexecuted outcomes. The challenger remains experimental. [Offline optimizer policy](ROUTING_POLICY.md) · [Development verification](PHASE_2D_REPORT.md)
