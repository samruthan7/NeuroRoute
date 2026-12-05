"""Summarize Phase 2D development runs without opening held-out tasks."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean, median

from benchmarks.runner.phase2d import MODES
from ml.collect.phase2a import FULL_OUTPUT, OUTPUT
from ml.prepare.phase2a import DATA, SPLITS, read_rows


def summarize(path: Path) -> dict:
    header, *rows = read_rows(path)
    test_ids = {row["id"] for row in read_rows(DATA / SPLITS) if row["split"] == "test"}
    assert len(test_ids) == 30
    assert test_ids.isdisjoint(header["tasks"])
    for base in (OUTPUT, FULL_OUTPUT):
        assert all(row["task_id"] not in test_ids for row in read_rows(base))
    runs = [row for row in rows if "index" in row]
    assert all(row["task_id"] in header["tasks"] for row in runs)
    policies = {}
    switches = defaultdict(list)
    for mode in (*MODES, "shadow"):
        matching = [row for row in runs if row["mode"] == mode]
        accepted = [row for row in matching if "run" in row]
        policies[mode] = {
            "n": len(matching),
            "http_statuses": Counter(str(row["post_status"]) for row in matching),
            "terminal_statuses": Counter(row["run"]["status"] for row in accepted),
            "correct": sum(row["correct"] is True for row in matching),
            "executed_routes": Counter(
                row["run"]["component_id"]
                for row in accepted
                if row["telemetry"]["attempts"]
            ),
            "median_client_wall_ms": median(row["client_wall_ms"] for row in matching)
            if matching
            else None,
            "median_server_wall_ms": median(
                row["run"]["run_wall_ms"] for row in accepted
            )
            if accepted
            else None,
        }
    paired = defaultdict(dict)
    shadow_rows = []
    for row in runs:
        if "routing" not in row or "decisions" not in row["routing"]:
            continue
        decision = row["routing"]["decisions"][0]
        if row["mode"] in {"capability", "learned"}:
            paired[row["task_id"]][row["mode"]] = row
        if decision["shadow"] is not None:
            shadow_rows.append(decision)
        for attempt in row["telemetry"]["attempts"]:
            timing = attempt["telemetry"]
            if timing["load_ns"] is None or timing["resident_before"] is None:
                continue
            resident = timing["resident_before"]
            condition = (
                "warm"
                if timing["model"] in resident
                else "switch"
                if resident
                else "cold"
            )
            switches[(timing["model"], condition)].append(timing["load_ns"] / 1e6)
    comparisons = [
        pair for pair in paired.values() if set(pair) == {"capability", "learned"}
    ]
    paired_wall_diffs = [
        pair["learned"]["run"]["run_wall_ms"] - pair["capability"]["run"]["run_wall_ms"]
        for pair in comparisons
    ]
    metric_diffs = defaultdict(list)
    for decision in shadow_rows:
        champion = decision["decision"]
        challenger = decision["shadow"]
        if champion["selected"] is None or challenger["selected"] is None:
            continue
        a = champion["candidates"][champion["selected"]]
        b = challenger["candidates"][challenger["selected"]]
        for key in ("correctness", "latency", "compute"):
            if a[key] is not None and b[key] is not None:
                metric_diffs[key].append(b[key] - a[key])
    agreed = sum(row["agrees"] is True for row in shadow_rows)
    history = [row["routing"]["decisions"] for row in runs if "routing" in row]
    cap_runs = [
        row
        for row in runs
        if row["request"].get("max_output_tokens") == 2 and "telemetry" in row
    ]
    cap_attempts = [
        attempt["telemetry"]["output_tokens"]
        for row in cap_runs
        for attempt in row["telemetry"]["attempts"]
        if attempt["telemetry"]["output_tokens"] is not None
    ]
    return {
        "version": "phase2d-summary-v1",
        "panel": header,
        "run_count": len(runs),
        "initial_residency": history[0][0]["runtime"]["resident_models"]
        if history
        else None,
        "persisted_revalidations": sum(len(decisions) > 1 for decisions in history),
        "predispatch_route_changes": sum(
            "PRE_DISPATCH_ROUTE_CHANGED" in decision["decision"]["reason_codes"]
            for decisions in history
            for decision in decisions
        ),
        "two_token_probe": {
            "accepted_runs": len(cap_runs),
            "measured_attempts": len(cap_attempts),
            "observed_max_tokens": max(cap_attempts) if cap_attempts else None,
        },
        "held_out_tasks": len(test_ids),
        "held_out_route_outcomes": 0,
        "policies": policies,
        "paired_execution": {
            "count": len(comparisons),
            "agreed": sum(
                pair["learned"]["run"]["component_id"]
                == pair["capability"]["run"]["component_id"]
                for pair in comparisons
            ),
            "median_learned_minus_capability_server_ms": median(paired_wall_diffs)
            if paired_wall_diffs
            else None,
            "note": "Separate executions can start with different residency and queue conditions.",
        },
        "provider_load": {
            f"{model}/{condition}": {
                "count": len(samples),
                "median_ms": median(samples),
            }
            for (model, condition), samples in sorted(switches.items())
        },
        "shadow": {
            "n": len(shadow_rows),
            "agreed": agreed,
            "disagreed": len(shadow_rows) - agreed,
            "champion_routes": Counter(
                row["decision"]["selected"] for row in shadow_rows
            ),
            "challenger_routes": Counter(
                row["shadow"]["selected"] for row in shadow_rows
            ),
            "median_overhead_ms": median(
                row["timings_ms"]["shadow_policy"] for row in shadow_rows
            )
            if shadow_rows
            else None,
            "mean_challenger_minus_champion_prediction": {
                metric: fmean(values) for metric, values in metric_diffs.items()
            },
        },
        "probes": [row for row in rows if "probe" in row],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(summarize(args.input), stream, indent=2, ensure_ascii=False)
        stream.write("\n")
