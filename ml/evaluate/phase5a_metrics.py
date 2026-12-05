"""Deterministic descriptive metrics for journaled benchmark evidence."""

from collections import Counter
from statistics import mean, quantiles

from ml.evaluate.phase5a_statistics import Pair, effects, paired_summary


def distribution(values: list[float]) -> dict:
    if not values:
        return {
            "observed": 0,
            "mean": None,
            "median": None,
            "p90": None,
            "p95": None,
            "maximum": None,
        }
    percentiles = (
        quantiles(values, n=100, method="inclusive") if len(values) > 1 else values * 99
    )
    return {
        "observed": len(values),
        "mean": mean(values),
        "median": percentiles[49],
        "p90": percentiles[89],
        "p95": percentiles[94],
        "maximum": max(values),
    }


def timings(row: dict) -> list[dict]:
    fixed = [
        attempt["telemetry"] for attempt in row.get("telemetry", {}).get("attempts", [])
    ]
    graph = [
        attempt["timing"]
        for event in row.get("events", [])
        for attempt in event["payload"].get("telemetry", {}).get("attempts", [])
    ]
    return fixed + graph


def strong_calls(row: dict) -> int:
    return sum(
        item.get("model") == "qwen2.5:7b"
        and item.get("provider_request_dispatched") is True
        for item in timings(row)
    )


def verification(scores: list[dict], records: list[dict]) -> dict:
    accepted = rejected_correct = scorable_correct = escalated = recovered = 0
    false_acceptances = improved = 0
    actions: Counter[str] = Counter()
    for score, record in zip(scores, records, strict=True):
        events = record.get("events", [])
        final = (events[-1]["payload"].get("verification") or {}) if events else {}
        verified = record["status"] == "completed" and bool(final)
        candidates = score.get("candidate_correctness", [])
        revised = any(event["kind"] == "graph.revised" for event in events)
        accepted += verified
        false_acceptances += verified and not score["correct"]
        scorable_correct += bool(candidates and candidates[-1])
        rejected_correct += bool(
            record["status"] == "abstained" and candidates and candidates[-1]
        )
        escalated += revised
        improved += bool(
            revised and len(candidates) > 1 and not candidates[0] and candidates[-1]
        )
        recovered += bool(
            revised and candidates and not candidates[0] and score["correct"]
        )
        actions.update(
            event["payload"]["action"]
            for event in events
            if event["kind"] == "escalation.requested"
        )
    return {
        "accepted": accepted,
        "false_acceptances": false_acceptances,
        "false_acceptance_rate": false_acceptances / accepted if accepted else None,
        "scorable_correct_candidates": scorable_correct,
        "correct_candidate_rejections": rejected_correct,
        "escalated_submissions": escalated,
        "candidate_improvements": improved,
        "correct_answers_recovered": recovered,
        "requested_actions": dict(actions),
        "answer_ece": None,
    }


def describe(scored: list[dict], outcomes: dict[str, dict]) -> dict:
    policies = {}
    for policy in sorted({row["policy"] for row in scored}):
        scores = [row for row in scored if row["policy"] == policy]
        records = [outcomes[f"{policy}/{row['task']}"] for row in scores]
        telemetry = [
            measurement for record in records for measurement in timings(record)
        ]
        answers = [
            score
            for score, record in zip(scores, records, strict=True)
            if score["status"] == "completed" and record.get("answer") is not None
        ]
        result = {
            "submitted": len(scores),
            "overall_correct": sum(row["correct"] for row in scores),
            "overall_accuracy": mean(row["correct"] for row in scores),
            "selective_accuracy": mean(row["correct"] for row in answers)
            if answers
            else None,
            "answer_coverage": len(answers) / len(scores),
            "statuses": dict(Counter(row["status"] for row in scores)),
            "all_submission_latency_ms": distribution(
                [
                    row["observed_wall_ms"]
                    for row in records
                    if "observed_wall_ms" in row
                ]
            ),
            "completed_latency_ms": distribution(
                [
                    row["observed_wall_ms"]
                    for row in records
                    if row["status"] == "completed" and "observed_wall_ms" in row
                ]
            ),
            "reported_model_attempts": dict(
                Counter(row["model"] for row in telemetry if row.get("model"))
            ),
            "strong_calls": sum(strong_calls(row) for row in records),
            "strong_calls_per_submission": mean(strong_calls(row) for row in records),
            "verification": verification(scores, records),
        }
        for key in ("category", "difficulty"):
            result[key] = {
                label: {
                    "submitted": sum(row[key] == label for row in scores),
                    "correct": sum(
                        row[key] == label and row["correct"] for row in scores
                    ),
                }
                for label in sorted({row[key] for row in scores})
            }
        for key in (
            "prefill_ns",
            "generation_ns",
            "load_ns",
            "input_tokens",
            "output_tokens",
        ):
            values = [row[key] for row in telemetry if row.get(key) is not None]
            result[key] = {
                "observed": len(values),
                "total": sum(values) if values else None,
            }
        policies[policy] = result
    return {"version": "phase5a-summary-v1", "policies": policies}


def compare(scored: list[dict], outcomes: dict[str, dict]) -> dict:
    scores = {(row["policy"], row["task"]): row for row in scored}
    comparisons = {}
    for challenger, baseline in (
        ("A", "B"),
        ("C", "B"),
        ("D", "B"),
        ("E", "B"),
        ("D", "F"),
        ("G", "F"),
        ("G", "C"),
        ("D", "G"),
        ("C", "H"),
        ("C", "I"),
        ("E", "J"),
        ("E", "D"),
    ):
        pairs = []
        for (policy, task), candidate in sorted(scores.items()):
            reference = scores.get((baseline, task))
            if policy != challenger or reference is None:
                continue
            evidence = candidate["category"] == "evidence_grounded"
            if (challenger, baseline) == ("G", "F") and not evidence:
                continue
            if (challenger, baseline) == ("G", "C") and evidence:
                continue
            ctr = outcomes[f"{challenger}/{task}"]
            base = outcomes[f"{baseline}/{task}"]
            pairs.append(
                Pair(
                    candidate["family"],
                    reference["correct"],
                    candidate["correct"],
                    base.get("observed_wall_ms"),
                    ctr.get("observed_wall_ms"),
                    strong_calls(base),
                    strong_calls(ctr),
                )
            )
        if pairs:
            families = len({pair.family for pair in pairs})
            comparisons[f"{challenger}_vs_{baseline}"] = (
                paired_summary(pairs)
                if families >= 2
                else {
                    "task_pairs": len(pairs),
                    "families": families,
                    "effects": effects(pairs),
                    "group_bootstrap_95_percent": {},
                }
            )
    return comparisons
