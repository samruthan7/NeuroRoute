"""Supplement the paired development aggregate using saved events only."""

import json
import math
import statistics
from collections import Counter
from datetime import datetime

from ml.evaluate.phase4_paired import ROOT, is_correct


def main():
    manifest = json.loads((ROOT / "manifest.json").read_bytes())
    tasks = {task["id"]: task for task in manifest["tasks"]}
    rows = [
        json.loads(line) for line in (ROOT / "live.jsonl").read_bytes().splitlines()
    ]
    assert [(r["task"], r["policy"]) for r in rows] == [
        (r["task"], r["policy"]) for r in manifest["order"]
    ]
    cases = []
    for row in rows:
        events = row.get("events", [])
        nodes = [e for e in events if e["kind"] == "node.started"]
        verifiers = [e for e in events if e["kind"] == "verification.started"]
        revisions = [e for e in events if e["kind"] == "graph.revised"]
        requested = [e for e in events if e["kind"] == "escalation.requested"]
        rejected = [e for e in events if e["kind"] == "escalation.rejected"]
        candidates = [
            e["payload"]["output"]["answer"]
            for e in events
            if e["kind"] == "node.completed" and e["node_id"] == "result"
        ]
        checks = [
            e["payload"]["findings"][0]
            for e in events
            if e["kind"] == "verification.completed"
        ]
        timing = [
            attempt["telemetry"]
            for attempt in row.get("telemetry", {}).get("attempts", [])
        ]
        timing += [
            a["timing"]
            for e in events
            for a in e["payload"].get("telemetry", {}).get("attempts", [])
        ]
        generated = [
            t["output_tokens"] for t in timing if t.get("output_tokens") is not None
        ]
        starts_after_expiry = None
        if events:
            expiry = datetime.fromisoformat(events[0]["payload"]["expires"])
            starts_after_expiry = sum(
                datetime.fromisoformat(e["created_at"]) >= expiry
                for e in nodes + verifiers
            )
            budget_violation = bool(
                starts_after_expiry
                or len(nodes) + len(verifiers) > row["request"].get("max_attempts", 12)
                or len(revisions) > 1
                or len(requested) != len(revisions)
                or len(verifiers) > 2
                or sum(generated) > manifest["budget"]["max_output_tokens"]
            )
        else:
            budget_violation = (
                sum(generated) > manifest["budget"]["max_output_tokens"]
                if generated
                else None
            )
        scored = [is_correct(tasks[row["task"]], candidate) for candidate in candidates]
        cases.append(
            {
                "policy": row["policy"],
                "task": row["task"],
                "candidate_correctness": scored,
                "correct_candidate_rejected": row["status"] == "abstained"
                and bool(scored and scored[-1]),
                "unscorable_rejected_candidate": row["status"] == "abstained"
                and not scored,
                "structural_repair": len(checks) == 2
                and checks[0]["status"] == "invalid"
                and checks[1]["reason"] == "structure_valid_semantics_unverified",
                "candidate_correctness_improvement": len(scored) == 2
                and not scored[0]
                and scored[1],
                "accepted_correctness_improvement": len(scored) == 2
                and not scored[0]
                and bool(row.get("correct")),
                "unsuccessful_escalation": bool(
                    revisions
                    and not row.get("correct")
                    and not (
                        len(checks) == 2
                        and checks[1]["reason"]
                        in {
                            "structure_valid_semantics_unverified",
                            "nli_entailment_signals",
                        }
                    )
                ),
                "actions": [e["payload"]["action"] for e in requested],
                "budget_denied": sum(
                    e["payload"].get("reason") == "remaining_budget" for e in rejected
                ),
                "budget_violation": budget_violation,
                "starts_after_expiry": starts_after_expiry,
                "journal_revision_span_ms": [
                    (
                        datetime.fromisoformat(b["created_at"])
                        - datetime.fromisoformat(a["created_at"])
                    ).total_seconds()
                    * 1000
                    for a, b in zip(requested, revisions)
                ],
                "provider_load_observations": [
                    {
                        "condition": "unknown"
                        if t["resident_before"] is None
                        else "warm"
                        if t["model"] in t["resident_before"]
                        else "switch"
                        if t["resident_before"]
                        else "cold",
                        "model": t["model"],
                        "load_ms": t["load_ns"] / 1e6,
                    }
                    for t in timing
                    if t.get("load_ns") is not None
                    and t.get("model")
                    and "resident_before" in t
                ],
                "strong_calls": sum(t.get("model") == "qwen2.5:7b" for t in timing),
                "verified_accepted": row["policy"] in {"D", "E"}
                and row["status"] == "completed",
            }
        )
    aggregate = {}
    for policy in manifest["policies"]:
        cohort = [row for row in cases if row["policy"] == policy]
        records = [row for row in rows if row["policy"] == policy]
        applicable = policy in {"D", "E"} and any(
            row["status"] != "ineligible" for row in records
        )
        accepted = sum(row["verified_accepted"] for row in cohort)
        wrong = (
            sum(
                row["status"] == "completed" and not row.get("correct")
                for row in records
            )
            if applicable
            else None
        )
        loads = [value for row in cohort for value in row["provider_load_observations"]]
        observation_count = sum(row["budget_violation"] is not None for row in cohort)
        rejected_correct = sum(row["correct_candidate_rejected"] for row in cohort)
        known_correct = sum(
            bool(row["candidate_correctness"] and row["candidate_correctness"][-1])
            for row in cohort
        )
        durations = sorted(row["wall_ms"] for row in records if "wall_ms" in row)
        aggregate[policy] = {
            "false_acceptance_rate_among_accepted": wrong / accepted
            if applicable and accepted
            else None,
            "correct_candidate_rejection_rate_among_known_correct": rejected_correct
            / known_correct
            if applicable and known_correct
            else None,
            "correct_candidate_rejections": rejected_correct if applicable else None,
            "unscorable_rejected_candidates": sum(
                row["unscorable_rejected_candidate"] for row in cohort
            )
            if applicable
            else None,
            "escalations_by_action": dict(
                Counter(action for row in cohort for action in row["actions"])
            )
            if applicable
            else None,
            "escalation_frequency": sum(bool(row["actions"]) for row in cohort)
            / len(cohort)
            if applicable
            else None,
            "budget_observations": observation_count,
            "budget_violations": sum(row["budget_violation"] is True for row in cohort)
            if observation_count
            else None,
            "p95_nearest_rank_ms": durations[math.ceil(0.95 * len(durations)) - 1]
            if durations
            else None,
            "strong_invocation_frequency": sum(
                bool(row["strong_calls"]) for row in cohort
            )
            / len(cohort)
            if any(row["status"] != "ineligible" for row in records)
            else None,
            "loads_by_residency": {
                condition: {
                    "observations": len(values),
                    "mean_ms": statistics.mean(values),
                }
                for condition in ("cold", "warm", "switch", "unknown")
                if (
                    values := [
                        value["load_ms"]
                        for value in loads
                        if value["condition"] == condition
                    ]
                )
            },
            **{
                field: sum(row[field] for row in cohort) if applicable else None
                for field in (
                    "structural_repair",
                    "candidate_correctness_improvement",
                    "accepted_correctness_improvement",
                    "unsuccessful_escalation",
                    "budget_denied",
                )
            },
        }
    baseline = {r["task"]: r for r in cases if r["policy"] == "B"}
    paired = {}
    for policy in ("A", "C", "D"):
        cohort = [r for r in cases if r["policy"] == policy]
        comparable = [(r, baseline[r["task"]]) for r in cohort]
        paired[policy] = {
            "strong_invocation_count_delta": sum(
                a["strong_calls"] - b["strong_calls"] for a, b in comparable
            ),
            "verified_coverage_delta": None,
        }
    report = {
        "version": "phase4-paired-development-extras-v1",
        "by_policy": aggregate,
        "vs_fixed_7b": paired,
        "cases": cases,
        "scope": "Candidate correctness is offline only. Journal span measures time between adjacent committed events, with transaction overhead unavailable separately. Ingest timing is stored separately from per-case request time.",
    }
    (ROOT / "metrics-extra.json").write_bytes(
        (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()
    )


if __name__ == "__main__":
    main()
