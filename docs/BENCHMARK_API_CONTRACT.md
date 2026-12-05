# Benchmark API contract

`GET /api/v1/benchmarks/{benchmark_id}` requires the existing FastAPI bearer principal. The server locates a versioned aggregate publication under the authenticated owner's runtime publication directory. Unauthorized requests receive 401 and missing or inaccessible publications receive 404. Unreadable or invalid publications receive 503.

The response returns a UUID, dataset and rubric identities, protocol and result digests, policy counts and distributions, paired effects, intervals, Pareto policies and limitations. Provider measurements can be null. Primary and ablation provenance remains separate. The Studio verifies owner access through this endpoint before serving the corresponding supplemental Phase 5A aggregate projection.

[Benchmark protocol](BENCHMARK_PROTOCOL.md) · [Phase 5A report](PHASE_5A_REPORT.md)
