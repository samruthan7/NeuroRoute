"""Reproduce the Phase 5A analysis offline from sealed inputs and journals."""

import argparse
import csv
import io
import json
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid5

from backend.app.api.benchmarks import PUBLICATIONS, BenchmarkSummary
from benchmarks.runner.phase5a_freeze import checked_protocol
from benchmarks.runner.phase5a_seal import canonical
from ml.evaluate.phase5a_metrics import compare, describe, distribution, timings
from ml.evaluate.phase5a_score import durable_outcomes, score


def frontier(policies: dict) -> list[str]:
    points = {
        key: (
            -item["overall_accuracy"],
            item["all_submission_latency_ms"]["mean"],
            item["strong_calls_per_submission"],
        )
        for key, item in policies.items()
        if key in "ABCDE"
        and item["all_submission_latency_ms"]["observed"] == item["submitted"]
    }
    return [
        key
        for key, point in points.items()
        if not any(
            other != point and all(a <= b for a, b in zip(other, point, strict=True))
            for other in points.values()
        )
    ]


def hypotheses(comparison: dict) -> dict:
    estimates = comparison["effects"]
    intervals = comparison["group_bootstrap_95_percent"]
    return {
        metric: {
            "minimum": minimum,
            "stretch": stretch,
            "effect": estimates[metric],
            "interval_95_percent": intervals[metric],
            "minimum_supported": intervals[metric] is not None
            and intervals[metric][0] >= minimum,
        }
        for metric, minimum, stretch in (
            ("latency_reduction", 0.20, 0.40),
            ("accuracy_difference", -0.05, -0.02),
            ("strong_call_reduction", 0.25, 0.50),
        )
    }


def calculate(directory: Path) -> tuple[dict, list[dict]]:
    primary = directory / "run.json"
    first = directory / "outcomes.sqlite"
    scored = score(primary, first)
    _, _, outcomes = durable_outcomes(primary, first)
    _, _, ablations = durable_outcomes(
        directory / "ablations.json", directory / "ablations.sqlite"
    )
    outcomes.update(ablations)
    result = describe(scored, outcomes)
    result["comparisons"] = compare(scored, outcomes)
    result["hypotheses"] = hypotheses(result["comparisons"]["D_vs_B"])
    result["pareto_policies"] = frontier(result["policies"])
    result["resources"] = resource_summary(directory)
    result["provider_regimes"] = provider_regimes(scored, outcomes)
    return result, scored


def resource_summary(directory: Path) -> dict:
    samples = [
        json.loads(line)
        for path in sorted(directory.glob("resources-*.jsonl"))
        for line in path.read_bytes().splitlines()
    ]
    return {
        "host_samples": len(samples),
        "host_measurements": {
            field: distribution(
                [row[field] for row in samples if row.get(field) is not None]
            )
            for field in (
                "system_cpu_percent",
                "system_memory_bytes_used",
                "gpu_utilization_percent",
                "gpu_memory_mib",
                "gpu_temperature_c",
            )
        },
        "energy_joules": None,
        "monetary_cost": None,
    }


def provider_regimes(scored: list[dict], outcomes: dict[str, dict]) -> dict:
    regimes: dict[str, dict[str, dict]] = {}
    for row in scored:
        key = f"{row['policy']}/{row['task']}"
        generation = next(
            (
                item
                for item in timings(outcomes[key])
                if item.get("model") in {"qwen2.5:1.5b", "qwen2.5:7b"}
                and item.get("provider_request_dispatched") is True
            ),
            None,
        )
        resident = generation.get("resident_before") if generation else None
        if resident is None:
            regime = "unavailable"
        elif generation["model"] in resident:
            regime = "warm"
        else:
            regime = "switch" if resident else "cold"
        regimes.setdefault(regime, {})[key] = row
    return {
        regime: {
            "policies": (
                metrics := describe(list(rows.values()), outcomes)["policies"]
            ),
            "pareto_policies": frontier(metrics),
            "comparison_design": "observational",
        }
        for regime, rows in sorted(regimes.items())
    }


def reproduce(directory: Path) -> bytes:
    first, rows = calculate(directory)
    second, replayed = calculate(directory)
    summary = canonical(first)
    if summary != canonical(second) or rows != replayed:
        raise ValueError("Offline scoring and metric replay differ")
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    (directory / "scored.csv").write_bytes(stream.getvalue().encode("utf-8"))
    (directory / "summary.json").write_bytes(summary)
    return summary


def publish(directory: Path, owner: UUID, payload: bytes, result: dict) -> UUID:
    protocol_digest, protocol = checked_protocol(directory)
    result_digest = sha256(payload).hexdigest()
    benchmark_id = uuid5(owner, f"{protocol_digest}/{result_digest}")
    policies = {}
    for label, item in result["policies"].items():
        policies[label] = {
            name: item[name]
            for name in (
                "submitted",
                "overall_correct",
                "overall_accuracy",
                "selective_accuracy",
                "answer_coverage",
                "statuses",
                "all_submission_latency_ms",
                "completed_latency_ms",
                "category",
                "difficulty",
            )
        } | {
            "component_counts": item["reported_model_attempts"],
            "compute": {
                key: item[key]["total"]
                for key in (
                    "prefill_ns",
                    "generation_ns",
                    "load_ns",
                    "input_tokens",
                    "output_tokens",
                )
            },
            "verification": {
                key: value
                for key, value in item["verification"].items()
                if key != "requested_actions"
            },
            "escalation": {
                key: item["verification"][key]
                for key in (
                    "escalated_submissions",
                    "candidate_improvements",
                    "correct_answers_recovered",
                )
            },
            "routing": {"strong_model_attempts": item["strong_calls"]},
        }
    publication = BenchmarkSummary.model_validate(
        {
            "id": benchmark_id,
            "provenance": {
                "dataset": "neuroroute-150-v1",
                "rubric": protocol["scorer"],
                "protocol_sha256": protocol_digest,
                "result_sha256": result_digest,
                "configuration_sha256": sha256(
                    canonical(protocol["settings"])
                ).hexdigest(),
            },
            "policies": policies,
            "comparisons": [
                {
                    "challenger": key[0],
                    "baseline": key[-1],
                    "task_pairs": item["task_pairs"],
                    "effects": item["effects"],
                    "confidence_intervals": item["group_bootstrap_95_percent"],
                }
                for key, item in result["comparisons"].items()
            ],
            "pareto_policies": result["pareto_policies"],
            "limitations": [
                "Six held-out task families limit precision and generalization.",
                "Host sampling measures shared resource use.",
                "Energy, monetary cost and calibrated answer confidence are unavailable.",
            ],
        }
    )
    target = PUBLICATIONS / str(owner) / f"{benchmark_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_bytes(canonical(publication.model_dump(mode="json")))
    temporary.replace(target)
    return benchmark_id


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--publish-for", type=UUID)
    args = parser.parse_args()
    payload = reproduce(args.directory)
    if args.publish_for:
        print(publish(args.directory, args.publish_for, payload, json.loads(payload)))


if __name__ == "__main__":
    main()
