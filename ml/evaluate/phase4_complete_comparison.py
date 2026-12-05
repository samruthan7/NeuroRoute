"""Reproduce the complete Phase 4 comparison from saved development outcomes."""

import csv
import json
import random
import statistics
from pathlib import Path
from tempfile import TemporaryDirectory

from ml.evaluate import phase4_paired as frozen
from ml.evaluate import phase4_paired_metrics as extra
from ml.evaluate.phase4_learned_arm import OUT, check, digest, originals

DERIVED = (
    "live.jsonl",
    "metrics.json",
    "scored.csv",
    "metrics-extra.json",
    "learned-vs-all.json",
)


def render(target):
    manifest = json.loads((OUT / "manifest.json").read_bytes())
    learned = [
        json.loads(line)
        for line in (OUT / "learned-live.jsonl").read_bytes().splitlines()
    ]
    slots = [item["task"] for item in manifest["order"] if item["policy"] == "E"]
    check([row["task"] for row in learned] == slots)
    evidence = json.loads((OUT / "document-ingest.json").read_bytes())
    for row in learned:
        check(row["policy"] == "E" and row["submission_status"] in (202, 422))
        if row["submission_status"] == 202:
            check(row["status"] in frozen.TERMINAL and bool(row["events"]))
        else:
            check(row["status"] == "ineligible" and "events" not in row)
        request = row["request"]
        check(request["routing_mode"] == "learned" and request["verify_answer"])
        check(request["budget"] == manifest["budget"])
        if row["task"] in evidence:
            check(request["document_id"] == evidence[row["task"]]["document_id"])
    source = (OUT / "original-live.jsonl").read_bytes().splitlines(keepends=True)
    replacement = iter(learned)
    merged = [
        (json.dumps(next(replacement)) + "\n").encode()
        if json.loads(line)["policy"] == "E"
        else line
        for line in source
    ]
    (target / "live.jsonl").write_bytes(b"".join(merged))
    (target / "manifest.json").write_bytes((OUT / "manifest.json").read_bytes())
    original_frozen_root, original_extra_root = frozen.ROOT, extra.ROOT
    try:
        frozen.ROOT = extra.ROOT = target
        frozen.aggregate()
        extra.main()
    finally:
        frozen.ROOT, extra.ROOT = original_frozen_root, original_extra_root
    with (target / "scored.csv").open(newline="", encoding="utf-8") as stream:
        scored = {(row["policy"], row["task"]): row for row in csv.DictReader(stream)}
    comparisons = {}
    for policy in ("A", "B", "C", "D"):
        pairs = [(scored["E", task], scored[policy, task]) for task in slots]
        deltas = [
            int(a["correct"] == "True") - int(b["correct"] == "True") for a, b in pairs
        ]
        rng = random.Random(42)
        samples = sorted(
            statistics.mean(rng.choices(deltas, k=len(deltas))) for _ in range(2000)
        )
        latencies = [
            float(a["wall_ms"]) - float(b["wall_ms"])
            for a, b in pairs
            if a["wall_ms"] and b["wall_ms"]
        ]
        comparisons[policy] = {
            "pairs": len(pairs),
            "learned_only_correct": deltas.count(1),
            "comparator_only_correct": deltas.count(-1),
            "mean_correctness_delta": statistics.mean(deltas),
            "descriptive_task_bootstrap_95": [samples[50], samples[1949]],
            "latency_pairs": len(latencies),
            "mean_latency_delta_ms": statistics.mean(latencies) if latencies else None,
            "strong_calls_delta": sum(
                int(a["strong_calls"] or 0) - int(b["strong_calls"] or 0)
                for a, b in pairs
            ),
        }
    extra_metrics = json.loads((target / "metrics-extra.json").read_bytes())
    check(
        extra_metrics["by_policy"]["E"]["budget_observations"]
        == sum(row["submission_status"] == 202 for row in learned)
    )
    check(extra_metrics["by_policy"]["E"]["budget_violations"] == 0)
    payload = {
        "comparison_version": "phase4-paired-development-v2",
        "learned_vs": comparisons,
        "learned_pre_dispatch_rejections": sum(
            row["submission_status"] == 422 for row in learned
        ),
        "accuracy_scope": "Pre-dispatch rejections count as no correct answer in paired correctness.",
        "latency_scope": "Separate learned wave. Natural serialized residency without forced eviction. "
        "Pairing does not control run order, residency or infrastructure timing.",
    }
    (target / "learned-vs-all.json").write_bytes(
        (json.dumps(payload, indent=2) + "\n").encode()
    )


def main():
    original = originals()
    auth = json.loads((OUT / "authorization.json").read_bytes())
    check(auth["original_sha256"] == original and auth["before"] == auth["after"])
    for source, target in (
        ("live.jsonl", "original-live.jsonl"),
        ("manifest.json", "manifest.json"),
        ("document-ingest.json", "document-ingest.json"),
    ):
        (OUT / target).write_bytes((frozen.ROOT / source).read_bytes())
    with (
        TemporaryDirectory(dir=".runtime") as first,
        TemporaryDirectory(dir=".runtime") as second,
    ):
        render(Path(first))
        render(Path(second))
        for name in DERIVED:
            check(digest(Path(first) / name) == digest(Path(second) / name))
            (OUT / name).write_bytes((Path(first) / name).read_bytes())
    check(originals() == original)
    reproducibility = {
        "offline_replays": 2,
        "byte_identical": {name: digest(OUT / name) for name in DERIVED},
        "original_artifacts_verified": original,
        "frozen_runner_sha256": digest(Path(frozen.__file__)),
        "learned_runner_sha256": digest(
            Path(__file__).with_name("phase4_learned_arm.py")
        ),
        "replay_runner_sha256": digest(Path(__file__)),
    }
    (OUT / "reproducibility.json").write_bytes(
        (json.dumps(reproducibility, indent=2) + "\n").encode()
    )
    files = sorted(path for path in OUT.iterdir() if path.name != "SHA256SUMS")
    (OUT / "SHA256SUMS").write_bytes(
        "".join(f"{digest(path)}  {path.name}\n" for path in files).encode()
    )
    print("Two offline replays reproduced all five derived artifacts byte for byte")


if __name__ == "__main__":
    main()
