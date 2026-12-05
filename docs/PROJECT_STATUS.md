# NeuroRoute project status

## Phase 6 release

Phase 6 was authorized from the approved Phase 5B checkpoint. The release adds Windows-native operation, production configuration and quotas, private Compose definitions, validation workflows and release documentation. The native demo passed 181 consolidated backend tests and eight production-browser checks, including seven authenticated cases. Strict production database trust, Docker runtime validation and public publication clearance remain open. No hosted deployment has been made. [Phase 6 report](PHASE_6_REPORT.md)

## Phase 5B Studio

Phase 5B was approved after all 21 engineering gates passed. Host telemetry, CPU NLI readiness, persisted retrieval similarity and server-filtered graph history passed final credential-backed validation. All 178 consolidated backend tests and seven authenticated browser cases passed. Model and aggregate integrity checks passed. Phase 6 remains gated. [Phase 5B report](PHASE_5B_REPORT.md)

## Phase 5A evaluation

Phase 5A recorded all 150 primary outcomes and completed a separately sealed 85-slot ablation recovery. Capability routing with verification and escalation reduced strong-model calls by 100% and missed the latency and accuracy targets. R6 remains open. Phase 5B is ready for separate review. [Phase 5A report](PHASE_5A_REPORT.md)

Updated 5 December 2026.

| Phase | Status | Evidence |
| --- | --- | --- |
| 0 · Architecture review | Approved | [Phase 0 report](PHASE_0_REPORT.md) |
| 1 · Computational foundation | Approved. All 16 acceptance checks passed. | [Phase 1 report](PHASE_1_REPORT.md) |
| 2A · Dataset engineering and correctness audit | Reviewed and approved. All 12 acceptance checks passed. Collection stopped at the 50-task development gate. | [Phase 2A report](PHASE_2A_REPORT.md) |
| 2B · Feature engineering and supervised training | Approved at the engineering acceptance level. All 16 engineering gates passed. | [Phase 2B report](PHASE_2B_REPORT.md) |
| 2C · Confidence calibration and multi-objective optimization | Reviewed and approved at the engineering acceptance level. All 16 engineering gates passed. | [Phase 2C report](PHASE_2C_REPORT.md) |
| 2D · Adaptive routing integration | Reviewed and approved at the engineering acceptance level. All 16 engineering gates passed. | [Phase 2D report](PHASE_2D_REPORT.md) |
| 3 · Dynamic execution | Complete and approved. All 13 engineering acceptance gates passed | [Phase 3 report](PHASE_3_REPORT.md) |
| 4 · Verification and correction | Complete and approved. All 20 gates passed within their documented scope. | [Phase 4 report](PHASE_4_REPORT.md) |
| 5A | Engineering evaluation complete. Recovered ablations retain cross-wave and repeated-task limitations. The accepted adverse finding leaves R6 performance acceptance open. | [Phase 5A report](PHASE_5A_REPORT.md) |
| 5B | Approved. All 21 engineering gates passed. | [Phase 5B report](PHASE_5B_REPORT.md) |
| 6 | Implementation and local validation. External deployment and publication gates remain open. | [Phase 6 report](PHASE_6_REPORT.md) |

The 150-task dataset remains frozen. The 120 development tasks have a route panel. Phase 5A recorded 150 primary submissions over the 30 held-out tasks in a separate evaluation workspace. The authoritative workspace is `C:/dev/NeuroRoute`. [Requirements traceability](REQUIREMENTS_TRACEABILITY.md)

Windows Application Control blocked the optional mypy check. Static type verification remains unverified. The Phase 2C suite passed 70 tests with live integration enabled, with zero failures and zero skips.

Phase 2C retained the raw route correctness estimates and the capability-based default candidate. The residency-aware multi-objective optimizer remains the experimental challenger. Each scored 14/30 on the reused development validation. Learned routing superiority, dependable calibration and latency prediction across residency conditions, live adaptive latency, and held-out generalization remain unresolved. Joblib serialization bytes may vary across runs. Reloaded model predictions reproduced in the Phase 2C replay. The [Phase 2C report](PHASE_2C_REPORT.md) records the evidence and its limits.

The complete Phase 2 cycle (2A–2D) is finished. Phase 3 implementation and database migration were explicitly authorized. Phase 2D verified 79 tests with live integration enabled, zero failures and zero skips. Both adaptive modes scored 7/12 on the reused development panel. All 30 held-out tasks still have zero route outcomes. The capability policy remains the default.

Phase 3 verified all five graph families and the database-backed execution lifecycle. The final live regression passed 87 tests with zero failures and zero skips. Manual revisions support a symbolic replacement or an additional symbolic branch. See [Phase 3 report](PHASE_3_REPORT.md).

## Phase 4 continuation

Phase 4 remains incomplete. The continuation added a complete audit of the original completed-answer cohort, synthetic NLI threshold measurements, exact numeric presentation handling and a transactional request/revision boundary. Larger-model and retrieval escalation, full lifecycle fault coverage and the paired live policy comparison remain open. [Phase 4 report](PHASE_4_REPORT.md)

## Phase 4 restoration and evaluation

Recovery verification passed under the Session Pooler. Four eligible paired policies completed their development panel. The authorized follow-up below records the learned arm and its budget compatibility blocker. The final consolidated live regression passed 152 tests. Phase 5A remains gated. [Phase 4 report](PHASE_4_REPORT.md)

## Gate 19 authorization and budget compatibility

The temporary development allowlist was applied and removed, with normal authorization verified before and after. The learned arm submitted the same 12 frozen tasks. Two symbolic graphs executed, and ten requests stopped at graph compilation because the learned correctness predictor supports the 256-token training cap and the panel caps output at 64 tokens. The five-policy attempt is reproducible and Gate 19 remains partial. Phase 4 stays open and Phase 5A remains gated. [Phase 4 report](PHASE_4_REPORT.md)

## Phase 4 final acceptance review

The compatible development panel completed all five arms and passed Gate 19. The consolidated live regression passed 153 tests with zero failures and zero skips. The original 64-token comparison remains evidence of the learned predictor compatibility limit. Capability is the default champion and learned routing remains an authorized challenger. No held-out task was accessed. Phase 4 engineering is complete and approved. Phase 5A is ready for separate authorization. [Phase 4 report](PHASE_4_REPORT.md)
