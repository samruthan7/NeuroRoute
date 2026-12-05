"""Audit the original Phase 4 decisions using frozen development evidence only."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from backend.app.execution.verification import Features, Finding, Status, decide

SOURCE = Path("artifacts/phase4/v1/verification-development.jsonl")
DEST = Path("artifacts/phase4/v2/rejection-audit.json")


def audit(raw: bytes) -> dict:
    rows = []
    seen = set()
    for line in raw.splitlines():
        source = json.loads(line)
        features = source["features"]
        key = (source["task_id"], features["route"])
        if key in seen or source["split"] not in {"train", "validation"}:
            raise ValueError("invalid development record identity")
        seen.add(key)
        if type(source["label"]) is not bool:
            raise ValueError("missing frozen correctness label")
        status = Status(features["arithmetic_status"])
        applicable = status != Status.NOT_APPLICABLE
        reasons = {
            "math": ["symbolic_equivalence_or_substitution"],
            "evidence": ["citation_provenance", "claim_support"],
            "structured": ["schema", "task_constraints"],
            "general": ["instruction_compliance", "independent_check"],
        }
        category = source["category"]
        family_type = (
            "math"
            if category in {"arithmetic", "algebra", "multi_step"}
            else "evidence"
            if category == "evidence_grounded"
            else "structured"
            if category == "structured"
            else "general"
        )
        decision = decide(
            Features(
                revision=0,
                route_id=features["route"],
                answer_length=features["answer_length"],
                truncated={"unknown": None, "true": True, "false": False}[
                    features["truncated"]
                ],
                findings=(
                    Finding(
                        verifier="arithmetic-residual",
                        status=status,
                        reason=source["reason"],
                        wall_ms=0,
                    ),
                ),
            ),
            completed=True,
            eligible_escalation=False,
        )
        accepted = decision.action == "ACCEPT"
        rows.append(
            {
                "task_id": key[0],
                "route": key[1],
                "family": source["family"],
                "category": category,
                "split": source["split"],
                "source_run": source["source_run"],
                "answer_sha256": source["answer_sha256"],
                "rubric_correct": source["label"],
                "accepted": accepted,
                "decision_reason": decision.reason,
                "recorded_verifier": "arithmetic-residual" if applicable else None,
                "arithmetic_status": status,
                "available_signals": features,
                "missing_signals": reasons[family_type]
                if not applicable or status == Status.UNSUPPORTED
                else [],
                "semantic_verification": "not_recorded",
                "verifier_execution_failure": status == Status.EXECUTION_FAILURE,
                "hard_constraint_violation": status
                in {Status.CONTRADICTED, Status.INVALID}
                or features["truncated"] == "true",
                "symbolic_correction_candidate": applicable and not accepted,
                "historical_escalation_eligibility": "unknown",
                "correct_but_rejected": source["label"] and not accepted,
            }
        )
    dimensions = ("category", "route", "arithmetic_status", "decision_reason")
    return {
        "schema_version": "phase4-rejection-audit-v1",
        "input_sha256": sha256(raw).hexdigest(),
        "meaning": "A rubric-correct rejection identifies a coverage gap. The audit does not establish that the original runtime could safely accept it.",
        "totals": dict(
            Counter(
                ("correct" if row["rubric_correct"] else "incorrect")
                + ("_accepted" if row["accepted"] else "_rejected")
                for row in rows
            )
        ),
        "breakdowns": {
            field: {
                value: {
                    "answers": sum(row[field] == value for row in rows),
                    "accepted": sum(
                        row[field] == value and row["accepted"] for row in rows
                    ),
                    "correct_rejected": sum(
                        row[field] == value and row["correct_but_rejected"]
                        for row in rows
                    ),
                }
                for value in sorted({row[field] for row in rows})
            }
            for field in dimensions
        },
        "answers": rows,
    }


def main() -> None:
    report = audit(SOURCE.read_bytes())
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_bytes((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    print(json.dumps(report["totals"], sort_keys=True))


if __name__ == "__main__":
    main()
