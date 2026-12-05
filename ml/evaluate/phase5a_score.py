"""Offline scoring from frozen answer keys and durably completed outcomes."""

import json
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from benchmarks.runner.phase5a import TERMINAL, ExecutionTask, Slot
from benchmarks.runner.phase5a_checkpoint import Journal
from benchmarks.runner.phase5a_freeze import ablation_order, check_test_manifest
from ml.evaluate.phase4_paired import is_correct
from ml.prepare.phase2a import DATA, DEVELOPMENT, HELD_OUT, read_manifest

DEVELOPMENT_FIXTURES = Path("artifacts/phase4/paired-comparison-v3/manifest.json")


def durable_outcomes(
    manifest_path: Path, checkpoint: Path
) -> tuple[dict, list[Slot], dict]:
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)
    slots = [Slot.model_validate(row) for row in manifest["order"]]
    expected_slots = {slot.key for slot in slots}
    if not checkpoint.is_file():
        raise ValueError("Execution journal does not exist")
    with closing(
        Journal(checkpoint, sha256(raw).hexdigest(), read_only=True)
    ) as journal:
        outcomes = journal.outcomes()
        if (
            len(expected_slots) != len(slots)
            or outcomes.keys() != expected_slots
            or journal.pending()
            or any(
                outcome.get("status") not in TERMINAL | {"pre_dispatch_rejection"}
                for outcome in outcomes.values()
            )
        ):
            raise ValueError("All execution outcomes must be durable before scoring")

    return manifest, slots, outcomes


def score(
    manifest_path: Path,
    checkpoint: Path,
    dataset: Path = DATA,
) -> list[dict]:
    manifest, slots, outcomes = durable_outcomes(manifest_path, checkpoint)
    held_out = manifest["population"] == "test"
    if held_out:
        check_test_manifest(manifest_path, manifest)
        directory = manifest_path.parent
        ablations, ablation_slots, ablation_results = durable_outcomes(
            directory / "ablations.json", directory / "ablations.sqlite"
        )
        source = (directory / "execution.jsonl").read_bytes()
        if (
            sha256(source).hexdigest() != manifest["execution_tasks_sha256"]
            or ablations["execution_tasks_sha256"] != manifest["execution_tasks_sha256"]
            or ablations["protocol_sha256"] != manifest["protocol_sha256"]
            or ablations["documents"] != manifest["documents"]
            or ablations.get("wave") != "ablations"
            or ablations["order"]
            != ablation_order(
                [
                    ExecutionTask.model_validate_json(line)
                    for line in source.splitlines()
                ],
                manifest["order"],
            )
        ):
            raise ValueError("Ablation manifest differs from the frozen design")
        slots.extend(ablation_slots)
        outcomes.update(ablation_results)
    elif manifest["population"] != "development":
        raise ValueError("Unknown scoring population")
    corpus = read_manifest(dataset, include_test=held_out)
    name = HELD_OUT if held_out else DEVELOPMENT
    payload = (dataset / name).read_bytes()
    if sha256(payload).hexdigest() != corpus["files_sha256"][name]:
        raise ValueError("Scoring corpus changed")
    tasks = {
        row["id"]: row for line in payload.splitlines() if (row := json.loads(line))
    }
    if not held_out and any(slot.task not in tasks for slot in slots):
        fixtures = json.loads(DEVELOPMENT_FIXTURES.read_bytes())["tasks"]
        tasks.update(
            {
                row["id"]: dict(row, difficulty="constructed_fixture")
                for row in fixtures
                if row["id"] not in tasks and row["id"].endswith("-fixture")
            }
        )
    results = []
    for slot in slots:
        task = tasks[slot.task]
        outcome = outcomes[slot.key]
        candidates = [
            event["payload"]["output"]["answer"]
            for event in outcome.get("events", [])
            if event["kind"] == "node.completed"
            and event.get("node_id") == "result"
            and isinstance(event["payload"].get("output", {}).get("answer"), str)
        ]
        results.append(
            {
                "task": slot.task,
                "policy": slot.policy,
                "family": task["group"],
                "category": task["category"],
                "difficulty": task["difficulty"],
                "status": outcome["status"],
                "correct": outcome["status"] == "completed"
                and is_correct(task, outcome.get("answer")),
                "candidate_correctness": [
                    is_correct(task, candidate) for candidate in candidates
                ],
            }
        )
    return results
