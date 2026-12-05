# Hackathon submission guide

**Pitch.** NeuroRoute compiles inference tasks into bounded computational graphs. It selects among two Qwen sizes, MiniLM retrieval and SymPy, exposes the decision and execution trail, and revises eligible outputs under explicit verification budgets.

**Submission description.** NeuroRoute is an adaptive inference orchestration engine for SNH-AI-02. Typed graphs, real local inference, versioned route estimators, durable event replay and owner-isolated evidence make orchestration decisions inspectable. The strongest engineering evidence is observable component execution and correction on development examples and a sealed comparative evaluation with clearly reported negative results.

| Primary policy | Correct | Mean latency |
| --- | ---: | ---: |
| Fixed Qwen 1.5B | 11/30 | 4.70 s |
| Fixed Qwen 7B | 18/30 | 12.88 s |
| Capability | 19/30 | 11.18 s |
| Capability + verification and escalation | 5/30 | 13.31 s |
| Learned + verification and escalation | 5/30 | 13.06 s |

Against fixed Qwen 7B, capability routing observed a 3.3 percentage-point improvement, 13.2% lower mean latency and 100% fewer 7B calls. Statistical superiority was not established. Each verified arm accepted five correct answers and abstained on 25 submissions. This accepted subset gives no general guarantee. The joint hypothesis was unmet and R6 remains open.

The symbolic comparison observed 10/10 correct with capability routing versus 4/10 without symbolic input. This is repeated-task evidence against a historical reference. The initial ablation infrastructure incident and the separate 85-submission recovery remain visible. [Primary evidence](PHASE_5A_REPORT.md) · [Recovery protocol](PHASE_5A_ABLATION_RECOVERY_PROTOCOL.md)

Show the typed graph, visible route decisions, exact symbolic revision, and journal replay as the key innovations. Next steps are independent replication, coverage-aware verifier research, and validated production hosting. Use the [demo script](DEMO_GUIDE.md). No submission, award, hosted URL or license is represented here.
