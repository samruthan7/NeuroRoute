# Resource scheduler

Ready nodes start in topological order. The scheduler waits for outcomes before releasing dependents. Failed prerequisites skip their descendants. The process-wide graph CPU permit and the existing symbolic worker permit each cap CPU concurrency at two. Graphs share the existing Ollama dispatch lock with fixed runs, while the provider retains its single permit and in-flight protection.

The end-to-end cutoff is a monotonic deadline anchored at request entry. Terminal persistence can finish after the cutoff. Each adapter receives one attempt and generation reservations sum to the graph token cap. The scheduler records reservation wait and adapter timings. Residency probes in the existing adapter run immediately before provider dispatch. Residency-aware ordering among multiple ready Ollama nodes, critical-path measurement and a separate configurable compute proxy remain open.
