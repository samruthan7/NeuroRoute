"""Reproduce the follow-up ablations and scoped historical comparisons offline."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from benchmarks.runner.phase5a_recovery import ORIGINAL, checked_recovery
from benchmarks.runner.phase5a_seal import canonical
from ml.evaluate.phase4_paired import is_correct
from ml.evaluate.phase5a_metrics import describe, strong_calls, timings
from ml.evaluate.phase5a_report import resource_summary
from ml.evaluate.phase5a_score import durable_outcomes
from ml.evaluate.phase5a_statistics import Pair, effects, paired_summary
from ml.prepare.phase2a import DATA, HELD_OUT, read_manifest, read_rows

CONTRASTS = (
    ("D", "F", "all"),
    ("G", "F", "evidence"),
    ("G", "C", "same_generation"),
    ("D", "G", "all"),
    ("C", "H", "evidence"),
    ("C", "I", "all"),
    ("E", "J", "all"),
)


def initial_model(outcome):
    return next(
        (
            item["model"]
            for item in timings(outcome)
            if (item.get("model") or "").startswith("qwen")
            and item.get("provider_request_dispatched")
        ),
        None,
    )


def analyze(directory):
    protocol_sha, _ = checked_recovery(directory)
    manifest, slots, outcomes = durable_outcomes(
        directory / "recovery.json", directory / "outcomes.sqlite"
    )
    read_manifest(DATA, include_test=True)
    corpus = {item["id"]: item for item in read_rows(DATA / HELD_OUT)}
    scored = []
    for slot in slots:
        task = corpus[slot.task]
        result = outcomes[slot.key]
        candidates = [
            output["answer"]
            for event in result.get("events", [])
            if event["kind"] == "node.completed"
            and event.get("node_id") == "result"
            and isinstance(
                (output := event["payload"].get("output") or {}).get("answer"), str
            )
        ]
        scored.append(
            {
                "task": slot.task,
                "policy": slot.policy,
                "family": task["group"],
                "category": task["category"],
                "difficulty": task["difficulty"],
                "status": result["status"],
                "correct": result["status"] == "completed"
                and is_correct(task, result.get("answer")),
                "candidate_correctness": [
                    is_correct(task, candidate) for candidate in candidates
                ],
            }
        )
    _, _, historical = durable_outcomes(
        ORIGINAL / "run.json", ORIGINAL / "outcomes.sqlite"
    )
    with (ORIGINAL / "scored.csv").open(newline="", encoding="utf-8") as source:
        reference = {
            (item["policy"], item["task"]): item["correct"] == "True"
            for item in csv.DictReader(source)
            if item["policy"] in "ABCDE"
        }
    reference.update({(row["policy"], row["task"]): row["correct"] for row in scored})
    all_outcomes = historical | outcomes
    comparisons = {}
    for challenger, baseline, eligible in CONTRASTS:
        pairs = []
        historical_reference = challenger in "ABCDE" or baseline in "ABCDE"
        for task, label in corpus.items():
            left, right = (challenger, task), (baseline, task)
            if left not in reference or right not in reference:
                continue
            a, b = all_outcomes["/".join(left)], all_outcomes["/".join(right)]
            in_evidence = label["category"] == "evidence_grounded"
            if eligible == "evidence" and not in_evidence:
                continue
            if eligible == "same_generation" and (
                in_evidence
                or not initial_model(a)
                or initial_model(a) != initial_model(b)
            ):
                continue
            latency = (
                (None, None)
                if historical_reference
                else (b.get("observed_wall_ms"), a.get("observed_wall_ms"))
            )
            pairs.append(
                Pair(
                    label["group"],
                    reference[right],
                    reference[left],
                    *latency,
                    strong_calls(b),
                    strong_calls(a),
                )
            )
        families = len({pair.family for pair in pairs})
        result = {"task_pairs": len(pairs), "families": families}
        if families > 1:
            result.update(paired_summary(pairs))
        elif pairs:
            result["effects"] = effects(pairs)
            result["latency_pairs"] = sum(
                pair.baseline_latency_ms is not None
                and pair.challenger_latency_ms is not None
                for pair in pairs
            )
        comparisons[f"{challenger}_vs_{baseline}"] = {
            **result,
            "historical_reference": historical_reference,
        }
    return {
        "protocol_sha256": protocol_sha,
        "original_protocol_sha256": manifest["protocol_sha256"],
        "scheduled": len(slots),
        "statuses": dict(Counter(row["status"] for row in scored)),
        "policies": describe(scored, outcomes)["policies"],
        "comparisons": comparisons,
        "resources": resource_summary(directory),
    }, scored


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    directory = args.directory
    result, scored = analyze(directory)
    replay, replay_scores = analyze(directory)
    payload = canonical(result)
    if payload != canonical(replay) or scored != replay_scores:
        raise ValueError("Offline ablation replay differs")
    (directory / "summary.json").write_bytes(payload)
    (directory / "scores.json").write_bytes(canonical(scored))
    _, slots, outcomes = durable_outcomes(
        directory / "recovery.json", directory / "outcomes.sqlite"
    )
    with (directory / "outcomes-raw.jsonl").open("wb") as stream:
        for slot in slots:
            stream.write(
                (
                    json.dumps(
                        {"slot": slot.key, "outcome": outcomes[slot.key]},
                        sort_keys=True,
                    )
                    + "\n"
                ).encode()
            )


if __name__ == "__main__":
    main()
