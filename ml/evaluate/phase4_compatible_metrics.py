"""Reproduce the compatible comparison offline from sealed requests and live rows."""

import csv
import json
import math
import random
import statistics
from pathlib import Path
from tempfile import TemporaryDirectory

from ml.evaluate import phase4_paired as frozen
from ml.evaluate import phase4_paired_metrics as extra
from ml.evaluate.phase4_compatible import ROOT, check, digest, save, sealed_sources

DERIVED = ("metrics.json", "metrics-extra.json", "scored.csv", "paired.json")


def paired(rows):
    scored = {(row["policy"], row["task"]): row for row in rows}
    tasks = [row["task"] for row in rows if row["policy"] == "E"]
    result = {}
    for challenger, comparators in (("A", "B"), ("C", "B"), ("D", "BC"), ("E", "ABCD")):
        for comparator in comparators:
            pairs = [
                (scored[challenger, task], scored[comparator, task]) for task in tasks
            ]
            deltas = [
                int(a["correct"] == "True") - int(b["correct"] == "True")
                for a, b in pairs
            ]
            timing = [
                float(a["wall_ms"]) - float(b["wall_ms"])
                for a, b in pairs
                if a["wall_ms"] and b["wall_ms"]
            ]
            wins, losses = deltas.count(1), deltas.count(-1)
            discordant = wins + losses
            rng = random.Random(42)
            bootstrap = sorted(
                statistics.mean(rng.choices(deltas, k=len(deltas))) for _ in range(2000)
            )
            result[f"{challenger}_vs_{comparator}"] = {
                "pairs": len(pairs),
                "challenger_only_correct": wins,
                "comparator_only_correct": losses,
                "accuracy_delta": statistics.mean(deltas),
                "descriptive_bootstrap_95": [bootstrap[50], bootstrap[1949]],
                "exact_mcnemar_p": min(
                    1.0,
                    2
                    * sum(
                        math.comb(discordant, i) for i in range(min(wins, losses) + 1)
                    )
                    / 2**discordant,
                ),
                "latency_pairs": len(timing),
                "mean_latency_delta_ms": statistics.mean(timing) if timing else None,
                "strong_call_delta": sum(
                    int(a["strong_calls"] or 0) - int(b["strong_calls"] or 0)
                    for a, b in pairs
                ),
            }
    return result


def audit_outcomes(outcomes, preflight):
    graphs = {(row["task"], row["policy"]): row for row in preflight}
    learned = []
    for row in outcomes:
        if row["policy"] != "E":
            continue
        key = row["task"], row["policy"]
        if not graphs[key]["initial_generation"]:
            continue
        route = row.get("snapshot", {}).get("routing") or {}
        decision = route.get("decision", {})
        selected = decision.get("selected")
        learned.append(
            {
                "task": row["task"],
                "mode": route.get("mode"),
                "selected": selected,
                "selected_method": decision.get("candidates", {})
                .get(selected, {})
                .get("method"),
                "generation_completed": any(
                    event["kind"] == "node.completed" and event["node_id"] == "generate"
                    for event in row.get("events", [])
                ),
            }
        )
    decisions = [
        decision
        for row in outcomes
        for event in row.get("events", [])
        if (decision := (event["payload"].get("verification") or {}).get("decision"))
    ]
    return {
        "generation_dependent_learned_routes": learned,
        "verification_decisions_observed": len(decisions),
        "verification_decisions_with_unset_reliability": sum(
            decision["reliability"] is None for decision in decisions
        ),
    }


def render(target):
    for name in ("manifest.json", "live.jsonl"):
        (target / name).write_bytes((ROOT / name).read_bytes())
    old_frozen, old_extra = frozen.ROOT, extra.ROOT
    try:
        frozen.ROOT = extra.ROOT = target
        frozen.aggregate()
        extra.main()
    finally:
        frozen.ROOT, extra.ROOT = old_frozen, old_extra
    for name in ("metrics.json", "metrics-extra.json"):
        path = target / name
        content = json.loads(path.read_bytes())
        content["version"] = content["version"].removesuffix("-v1") + "-v3"
        path.write_bytes(
            (json.dumps(content, indent=2, sort_keys=True) + "\n").encode()
        )
    with (target / "scored.csv").open(newline="", encoding="utf-8") as file:
        scores = list(csv.DictReader(file))
    for row in scores:
        if row["output_tokens"] and row["policy"] in "AB":
            check(int(row["output_tokens"]) <= 256)
    results = {"version": "phase4-paired-development-v3", "comparisons": paired(scores)}
    (target / "paired.json").write_bytes(
        (json.dumps(results, indent=2) + "\n").encode()
    )


def main():
    manifest = json.loads((ROOT / "manifest.json").read_bytes())
    check(manifest["source_checksums"] == sealed_sources())
    auth = json.loads((ROOT / "authorization.json").read_bytes())
    check(auth["before"] == auth["after"])
    requests = json.loads((ROOT / "requests.json").read_bytes())
    outcomes = [
        json.loads(line) for line in (ROOT / "live.jsonl").read_bytes().splitlines()
    ]
    check(len(requests) == len(outcomes) == 60)
    for request, row in zip(requests, outcomes, strict=True):
        check(
            all(row[field] == request[field] for field in ("policy", "task", "request"))
        )
    with (
        TemporaryDirectory(dir=".runtime") as first_dir,
        TemporaryDirectory(dir=".runtime") as second_dir,
    ):
        first, second = Path(first_dir), Path(second_dir)
        render(first)
        render(second)
        for name in DERIVED:
            check(digest(first / name) == digest(second / name))
            (ROOT / name).write_bytes((first / name).read_bytes())
    save(
        "reproducibility.json",
        {
            "offline_replays": 2,
            "rows": len(outcomes),
            "byte_identical": {name: digest(ROOT / name) for name in DERIVED},
            "prior_artifacts_verified": sealed_sources(),
            "replay_runner_sha256": digest(Path(__file__)),
            "budget_contract_source_sha256": {
                name: digest(Path(name))
                for name in (
                    "backend/app/schemas.py",
                    "backend/app/execution/dag.py",
                    "backend/app/execution/graph_compiler.py",
                )
            },
            "live_policy_audit": audit_outcomes(
                outcomes, json.loads((ROOT / "preflight.json").read_bytes())
            ),
        },
    )
    paths = sorted(path for path in ROOT.iterdir() if path.name != "SHA256SUMS")
    (ROOT / "SHA256SUMS").write_bytes(
        "".join(f"{digest(path)}  {path.name}\n" for path in paths).encode()
    )
    print(
        "60 frozen requests matched, both offline metric replays agree, prior checksums verified"
    )


if __name__ == "__main__":
    main()
