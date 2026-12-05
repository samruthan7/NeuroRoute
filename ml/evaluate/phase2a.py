"""Validate the collected panel and reproduce the development-only results."""

import argparse
from collections import Counter
from pathlib import Path
from statistics import mean, quantiles
from typing import Any

from backend.app.schemas import AttemptSnapshotV1
from benchmarks.runner.phase2a_residency import PATH as RESIDENCY
from benchmarks.runner.phase2a_residency import REPEATS, SEQUENCE, observed
from ml.collect.phase2a import CANDIDATES, OUTPUT, Outcome, RouteConfig, checkpoint
from ml.prepare.phase2a import (
    checksum,
    json_file,
    load_development,
    read_rows,
    validate,
)

REPORT_DIR = Path("artifacts/phase2a")


def stats(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"n": 0, "mean": None, "p50": None, "p90": None, "p95": None}
    percentiles = (
        quantiles(values, n=100, method="inclusive") if len(values) > 1 else values * 99
    )
    return {
        "n": len(values),
        "mean": mean(values),
        "p50": percentiles[49],
        "p90": percentiles[89],
        "p95": percentiles[94],
    }


def summarise_route(rows: list[Outcome]) -> dict[str, Any]:
    executions = [r for r in rows if r.run is not None]
    final_timing = [r.attempts[-1].telemetry for r in executions if r.attempts]
    return {
        "counts": {
            label: sum(r.evaluation == label for r in rows)
            for label in ("correct", "incorrect", "execution_failed", "ineligible")
        },
        "by_category": {
            cat: dict(Counter(r.evaluation for r in rows if r.category == cat))
            for cat in sorted({r.category for r in rows})
        },
        "run_wall_seconds": stats(
            [
                r.run.run_wall_ms / 1000
                for r in executions
                if r.run and r.run.run_wall_ms is not None
            ]
        ),
        "client_seconds": stats(
            [r.collector_seconds for r in executions if r.collector_seconds is not None]
        ),
        "load_seconds": stats(
            [t.load_ns / 1e9 for t in final_timing if t.load_ns is not None]
        ),
        "generation_seconds": stats(
            [t.generation_ns / 1e9 for t in final_timing if t.generation_ns is not None]
        ),
        "observed_residency": dict(Counter(observed(r.attempts) for r in executions)),
        "stop_reasons": dict(
            Counter(
                str(getattr(r.run.result, "stop_reason", None))
                for r in executions
                if r.run and r.config.model
            )
        ),
    }


def latency(row: Outcome) -> float:
    if row.run is None or row.run.run_wall_ms is None:
        raise ValueError("Oracle candidate lacks observed run latency")
    return row.run.run_wall_ms / 1000


def oracle(panel: dict[str, dict[str, Outcome]]) -> dict[str, Any]:
    paired: Counter[str] = Counter()
    choices: Counter[str] = Counter()
    savings_vs_correct_strong: list[float] = []
    fastest_latency: list[float] = []
    no_correct = []
    symbolic_correct = 0
    llm_oracle_correct = 0
    fastest_llm_savings: list[float] = []
    for task_id, rows in panel.items():
        fast, strong, symbolic = (rows[route] for route in CANDIDATES)
        if fast.correct is None or strong.correct is None:
            pair = "missing_binary_label"
        elif fast.correct and strong.correct:
            pair = "both_correct"
        elif fast.correct:
            pair = "small_only"
        elif strong.correct:
            pair = "strong_only"
        else:
            pair = "both_incorrect"
        paired[pair] += 1
        symbolic_correct += symbolic.correct is True
        llm_oracle_correct += fast.correct is True or strong.correct is True
        if fast.correct is True and strong.correct is True:
            fastest_llm_savings.append(
                latency(strong) - min(latency(fast), latency(strong))
            )
        correct = [row for row in rows.values() if row.correct is True]
        if not correct:
            no_correct.append(task_id)
            continue
        chosen = min(correct, key=lambda row: (latency(row), row.config.id))
        choices[chosen.config.id] += 1
        fastest_latency.append(latency(chosen))
        if strong.correct:
            savings_vs_correct_strong.append(latency(strong) - latency(chosen))
    strong_calls = choices["qwen-strong"]
    solved = len(panel) - len(no_correct)
    return {
        "protocol": "offline-oracle-development-v1",
        "tasks": len(panel),
        "llm_pair_counts": {
            key: paired[key]
            for key in (
                "both_correct",
                "small_only",
                "strong_only",
                "both_incorrect",
                "missing_binary_label",
            )
        },
        "symbolic_eligible_and_correct": symbolic_correct,
        "llm_only_oracle_correct": llm_oracle_correct,
        "any_eligible_route_correct": solved,
        "no_correct_route_task_ids": no_correct,
        "fastest_correct_choices": {route: choices[route] for route in CANDIDATES},
        "fastest_correct_latency_seconds": stats(fastest_latency),
        "saved_seconds_vs_strong_on_strong_correct_tasks": stats(
            savings_vs_correct_strong
        ),
        "saved_seconds_vs_strong_on_both_llms_correct_tasks": stats(
            fastest_llm_savings
        ),
        "total_seconds_saved_vs_strong_on_strong_correct_tasks": sum(
            savings_vs_correct_strong
        ),
        "fixed_strong_invocations": len(panel),
        "oracle_strong_invocations": strong_calls,
        "potential_fewer_strong_invocations_among_solved_tasks": solved - strong_calls,
        "oracle_abstentions": len(no_correct),
    }


def residency_summary(
    path: Path, manifest_hash: str, dev_ids: set[str], configs: dict[str, RouteConfig]
) -> dict[str, Any]:
    rows = read_rows(path)
    if len(rows) != len(SEQUENCE) * REPEATS:
        raise ValueError("Residency panel is incomplete")
    ids = set()
    measures: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for index, (row, step) in enumerate(zip(rows, SEQUENCE * REPEATS, strict=True)):
        label, route, condition = step
        run = row["run"]
        attempts = [AttemptSnapshotV1.model_validate(a) for a in row["attempts"]]
        actual = observed(attempts)
        if (
            run["id"] in ids
            or row["manifest_sha256"] != manifest_hash
            or row["task_id"] not in dev_ids
            or row["index"] != index
            or row["repeat"] != index // len(SEQUENCE) + 1
            or (row["intended"], run["component_id"], row["condition"])
            != (label, route, condition)
            or row["observed"] != actual
            or RouteConfig.model_validate(row["config"]) != configs[route]
        ):
            raise ValueError("Residency evidence is inconsistent")
        ids.add(run["id"])
        if label == "setup":
            continue
        timing = attempts[-1].telemetry if attempts else None
        values = measures.setdefault((label, route), [])
        values.append(
            {
                "repeat": row["repeat"],
                "observed": actual,
                "run_status": run["status"],
                "run_wall_seconds": run["run_wall_ms"] / 1000
                if run["run_wall_ms"] is not None
                else None,
                "load_seconds": timing.load_ns / 1e9
                if timing and timing.load_ns is not None
                else None,
                "generation_seconds": timing.generation_ns / 1e9
                if timing and timing.generation_ns is not None
                else None,
            }
        )
    return {
        "task_id": rows[0]["task_id"],
        "rows": len(rows),
        "sha256": checksum(path),
        "groups": {
            f"{label}/{route}": values for (label, route), values in measures.items()
        },
        "confirmed_intended": sum(
            measure["observed"] == label
            for (label, _), values in measures.items()
            for measure in values
        ),
    }


def analyse(
    outcomes: Path, residency: Path
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    manifest_hash, tasks = load_development()
    configs = {
        row["config"]["id"]: RouteConfig.model_validate(row["config"])
        for row in read_rows(outcomes)
    }
    if set(configs) != set(CANDIDATES):
        raise ValueError("Missing route configuration")
    rows = checkpoint(outcomes, manifest_hash, tasks, configs)
    if len(rows) != len(tasks) * len(CANDIDATES):
        raise ValueError("The authorized development collection is incomplete")
    panel = {
        t.id: {route: rows[f"{t.id}/{route}"] for route in CANDIDATES} for t in tasks
    }
    report = validate()
    probes = residency_summary(residency, manifest_hash, set(panel), configs)
    report.update(
        {
            "outcome_checksum_sha256": checksum(outcomes),
            "outcome_rows": len(rows),
            "development_categories": dict(Counter(t.category for t in tasks)),
            "development_difficulty": dict(Counter(t.difficulty for t in tasks)),
            "executed_routes": sum(r.run is not None for r in rows.values()),
            "ineligible": sum(r.evaluation == "ineligible" for r in rows.values()),
            "invalid_or_missing_labels": 0,
            "execution_failures_without_label": sum(
                r.evaluation == "execution_failed" for r in rows.values()
            ),
            "held_out_outcomes": 0,
            "residency": probes,
        }
    )
    route_stats = {
        route: summarise_route([r for r in rows.values() if r.config.id == route])
        for route in CANDIDATES
    }
    per_route_mean = {
        route: route_stats[route]["client_seconds"]["mean"] for route in CANDIDATES
    }
    workload: dict[str, dict[str, int]] = {}
    estimate: dict[str, float] = {}
    all_development_count = 120
    total_symbolic = report["symbolic_eligible_by_split"]
    for name, llm, sym in (
        (
            "remaining_development",
            all_development_count - len(tasks),
            total_symbolic.get("train", 0)
            + total_symbolic.get("validation", 0)
            - report["symbolic_eligible_at_gate"],
        ),
        (
            "held_out_future_gate",
            report["splits"]["test"],
            total_symbolic.get("test", 0),
        ),
    ):
        workload[name] = {"qwen-fast": llm, "qwen-strong": llm, "symbolic": sym}
        estimate[name] = sum(
            n * per_route_mean[route] for route, n in workload[name].items()
        )
    elapsed = sum(r.collector_seconds or 0 for r in rows.values())
    executions = [
        r.run for r in rows.values() if r.run and r.run.finished_at is not None
    ]
    first = min(r.created_at for r in executions)
    last = max(r.finished_at for r in executions if r.finished_at is not None)
    window = (last - first).total_seconds()
    throughput = {
        "route_stats": route_stats,
        "residency": probes,
        "sum_client_seconds": elapsed,
        "observed_submission_to_last_terminal_seconds": window,
        "window_executions_per_minute": report["executed_routes"] / window * 60,
        "executions_per_minute": report["executed_routes"] / elapsed * 60,
        "remaining_workload": workload,
        "estimated_client_seconds": estimate,
        "total_estimated_client_seconds": sum(estimate.values()),
    }
    return report, throughput, oracle(panel)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--outcomes", type=Path, default=OUTPUT)
    parser.add_argument("--residency", type=Path, default=RESIDENCY)
    parser.add_argument("--output-directory", type=Path, default=REPORT_DIR)
    args = parser.parse_args()
    report = analyse(args.outcomes, args.residency)
    args.output_directory.mkdir(parents=True, exist_ok=True)
    for name, payload in zip(
        ("validation", "throughput", "development-oracle"), report, strict=True
    ):
        json_file(args.output_directory / f"{name}-v1.json", payload)
    print(
        f"Validated {report[0]['outcome_rows']} candidate rows and wrote three reports."
    )


if __name__ == "__main__":
    main()
