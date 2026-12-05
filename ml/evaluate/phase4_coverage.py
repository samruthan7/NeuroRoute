"""Compare the frozen Phase 4 policy against exact presentation normalization."""

import asyncio
import json
from pathlib import Path

from ml.evaluate.phase4_rejection_audit import SOURCE, audit
from ml.evaluate.phase4_verification import OUTCOMES, TASKS, compare, load, replay

OUTPUT = Path("artifacts/phase4/v2/exact-presentation-coverage.json")


def summarize(rows):
    accepted = [row for row in rows if row["accepted"]]
    correct = sum(row["rubric_correct"] for row in accepted)
    return {
        "answers": len(rows),
        "accepted": len(accepted),
        "coverage": len(accepted) / len(rows),
        "accepted_answer_accuracy": correct / len(accepted) if accepted else None,
        "false_acceptance_count": len(accepted) - correct,
        "correct_rejected": sum(row["correct_but_rejected"] for row in rows),
    }


async def main():
    original = audit(SOURCE.read_bytes())
    tasks, tasks_hash = load(TASKS)
    outcomes, outcomes_hash = load(OUTCOMES)
    replayed = [
        row async for row in replay(tasks, outcomes, normalize_presentation=True)
    ]
    raw = b"\n".join(json.dumps(row, sort_keys=True).encode() for row in replayed)
    updated = audit(raw)
    before, after = original["answers"], updated["answers"]
    old_index = {(row["task_id"], row["route"]): row for row in before}
    new_index = {(row["task_id"], row["route"]): row for row in after}
    if old_index.keys() != new_index.keys() or any(
        (row["answer_sha256"], row["rubric_correct"])
        != (new_index[key]["answer_sha256"], new_index[key]["rubric_correct"])
        for key, row in old_index.items()
    ):
        raise ValueError("coverage cohorts differ")
    report = {
        "schema_version": "phase4-exact-presentation-coverage-v1",
        "source_sha256": {
            "tasks": tasks_hash,
            "outcomes": outcomes_hash,
            "original": original["input_sha256"],
        },
        "original": summarize(before),
        "normalized": summarize(after),
        "by_category": updated["breakdowns"]["category"],
        "grouped_reliability": compare(replayed, include_risk_coverage=True),
        "changes": [
            {"before": old, "after": new_index[key]}
            for key, old in old_index.items()
            if old["arithmetic_status"] != new_index[key]["arithmetic_status"]
            or old["accepted"] != new_index[key]["accepted"]
        ],
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    print(
        json.dumps({key: report[key] for key in ("original", "normalized", "changes")})
    )


if __name__ == "__main__":
    asyncio.run(main())
