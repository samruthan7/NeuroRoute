# Phase 0 architecture review

Phase 0 was explicitly approved in the Phase 1 authorization. The source design is the [architecture](ARCHITECTURE.md), [implementation plan](IMPLEMENTATION_PLAN.md), [traceability matrix](REQUIREMENTS_TRACEABILITY.md), and [master build guide (source reference)](PUBLIC_RELEASE.md#omitted-material). The authoritative checkout was `C:/dev/NeuroRoute`. At Phase 1 intake it had no commits, implementation files, test suite, or standalone earlier report. All 25 PDF pages were extractable. The repository copy's SHA-256 was `D449DD05BBA0853ED1BAAE1A73E41A77DAF21FC0D0DDEB3EF511C97505DAD9E3`.

## Verified evidence available at intake

| Area | Evidence |
| --- | --- |
| Toolchain | The implementation plan records Python 3.12.6, uv 0.12.5, Node.js 24.21.0, npm 11.19.0 and Git 2.55.0.windows.4. Python and uv were rechecked at Phase 1 intake. |
| Ollama | The plan records client and server 0.40.19 and successful version, tag and residency probes. The Phase 1 authorization records successful real generation by both Qwen models in Phase 0. The original sanitized HTTP response transcripts are unavailable. |
| Hardware | Six physical CPU cores, 12 logical processors, 15.23 GiB usable physical RAM, and NVIDIA RTX 3050 Laptop GPU with 6,144 MiB VRAM, as recorded in the plan. |
| Database | The plan records authentication over direct IPv6, PostgreSQL 17.12, TLS 1.3 and pgvector 0.8.2. A Phase 1 migration-identity preflight independently confirmed authentication and versions. |
| Git and credentials | Phase 1 intake confirmed that the existing `.env` was ignored and that Git had no commits or tracked files. |

The [hardware CSV](../artifacts/hardware_benchmark.csv) contains four earlier observations. The 1.5B model took 5.48 seconds cold and 2.18 seconds warm. The 7B model took 14.04 seconds cold and 6.12 seconds warm. The respective load measurements were 3.25/0.01 and 7.69/0.01 seconds. Each point is a single observation with 46 input tokens. No Phase 0 switch measurements or variance estimates are available.

## Open items carried into Phase 1

Effective Ollama parallelism, Flash Attention and server-wide residency limits remained partially unverified. Phase 1 was authorized to enforce its own dispatch limit and verify actual adapter behavior, restricted database access, and fixed baseline collection.
