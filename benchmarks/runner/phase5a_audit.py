"""Audit the Phase 5A split without opening the held-out task file."""

import json
from collections import Counter
from pathlib import Path

from ml.prepare.phase2a import DATA, SPLITS, load_development, read_manifest, read_rows


def audit(root: Path = DATA) -> dict:
    manifest = read_manifest(root, include_test=False)
    _, development = load_development(root, full=True)
    assignments = read_rows(root / SPLITS)
    counts = Counter(row["split"] for row in assignments)
    if counts != {"train": 90, "validation": 30, "test": 30}:
        raise ValueError("Unexpected frozen split counts")
    if len({row["id"] for row in assignments}) != len(assignments):
        raise ValueError("Duplicate task identifiers")
    if len({row["prompt_sha256"] for row in assignments}) != len(assignments):
        raise ValueError("Duplicate prompt digests")

    families: dict[str, set[str]] = {}
    for row in assignments:
        families.setdefault(row["group"], set()).add(row["split"])
    if any(len(splits) != 1 for splits in families.values()):
        raise ValueError("Task family crosses splits")
    family_counts = Counter(next(iter(splits)) for splits in families.values())
    if family_counts != {"train": 18, "validation": 6, "test": 6}:
        raise ValueError("Unexpected frozen family counts")
    if {task.id for task in development} != {
        row["id"] for row in assignments if row["split"] != "test"
    }:
        raise ValueError("Development identities do not match split assignments")
    return {
        "dataset": manifest["dataset"],
        "rubric": manifest["rubric"],
        "task_counts": dict(counts),
        "family_counts": dict(family_counts),
        "held_out_file_read": False,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True, indent=2))
