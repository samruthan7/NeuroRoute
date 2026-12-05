"""Run a frozen, independently labeled synthetic NLI challenge panel."""

import json
from hashlib import sha256
from pathlib import Path

from backend.app.execution.nli import MODEL_ID, MODEL_REVISION, Batch, CpuNli, Pair

# Each row defines one relation independently of the model's prediction.
PANEL = (
    (
        "schedule",
        "evaluation",
        "The ferry leaves at 09:15 every weekday.",
        "On Monday the ferry departs at 09:15.",
        "entailment",
        "Monday is a weekday.",
    ),
    (
        "schedule",
        "evaluation",
        "The ferry leaves at 09:15 every weekday.",
        "On Monday the ferry departs at 10:15.",
        "contradiction",
        "The departure times differ.",
    ),
    (
        "schedule",
        "evaluation",
        "The ferry leaves at 09:15 every weekday.",
        "The ferry has a cafeteria.",
        "neutral",
        "Amenities are unspecified.",
    ),
    (
        "collection",
        "development",
        "No glass containers are accepted.",
        "Glass containers are accepted.",
        "contradiction",
        "The claim reverses an explicit negation.",
    ),
    (
        "collection",
        "development",
        "No glass containers are accepted.",
        "Glass containers cannot be submitted.",
        "entailment",
        "The claim paraphrases the rule.",
    ),
    (
        "collection",
        "development",
        "No glass containers are accepted.",
        "Paper containers are accepted.",
        "neutral",
        "Paper is unspecified.",
    ),
    (
        "ticket",
        "evaluation",
        "The ticket includes lunch.",
        "The ticket includes lunch and dinner.",
        "neutral",
        "Only the lunch clause is supported.",
    ),
    (
        "ticket",
        "evaluation",
        "The ticket includes lunch. Dinner is sold separately.",
        "The ticket includes lunch and dinner.",
        "contradiction",
        "The second chunk rules out included dinner.",
    ),
    (
        "ticket",
        "evaluation",
        "The ticket includes lunch. Dinner is sold separately.",
        "Lunch is included in the ticket.",
        "entailment",
        "The first chunk supports the claim.",
    ),
    (
        "archive",
        "development",
        "The archive opened in 1998.",
        "The archive closes at 6 p.m.",
        "neutral",
        "The cited opening year does not establish daily hours.",
    ),
    (
        "archive",
        "development",
        "The archive opened in 1998.",
        "The archive opened in 1999.",
        "contradiction",
        "The years differ.",
    ),
    (
        "archive",
        "development",
        "The archive opened in 1998.",
        "The archive began operating in 1998.",
        "entailment",
        "The claim restates the opening year.",
    ),
    (
        "bulletins",
        "evaluation",
        "The library is open on Sunday.",
        "The library is open on Sunday.",
        "entailment",
        "One bulletin supports the claim.",
    ),
    (
        "bulletins",
        "evaluation",
        "The library is closed on Sunday.",
        "The library is open on Sunday.",
        "contradiction",
        "The companion bulletin conflicts with the claim.",
    ),
    (
        "bulletins",
        "evaluation",
        "The library is open on Sunday.",
        "The library is open on Saturday.",
        "neutral",
        "The bulletin gives no Saturday hours.",
    ),
)

LABELS = ("entailment", "contradiction", "neutral")
THRESHOLDS = (0.5, 0.7, 0.85, 0.95, 0.99)
OUTPUT = Path("artifacts/phase4/v2/nli-threshold-analysis.json")


def summarize(rows, threshold):
    matrix = {actual: dict.fromkeys(LABELS, 0) for actual in LABELS}
    for row in rows:
        score = row["score"]
        predicted = row["prediction"] if score >= threshold else "neutral"
        matrix[row["label"]][predicted] += 1
    metrics = {}
    for label in LABELS:
        tp = matrix[label][label]
        selected = sum(values[label] for values in matrix.values())
        support = sum(matrix[label].values())
        metrics[label] = {
            "precision": tp / selected if selected else None,
            "recall": tp / support if support else None,
            "support": support,
        }
        if label != "neutral":
            metrics[label]["false_positive_rate"] = (selected - tp) / (
                len(rows) - support
            )
    accepted = sum(values["entailment"] for values in matrix.values())
    return {
        "threshold": threshold,
        "confusion": matrix,
        "classes": metrics,
        "entailment_coverage": accepted / len(rows),
        "false_acceptances": accepted - matrix["entailment"]["entailment"],
    }


def main():
    engine = CpuNli()
    rows = []
    for family, split, premise, claim, label, rationale in PANEL:
        prediction = engine.predict(
            Batch(pairs=(Pair(premise=premise, claim=claim),))
        ).predictions[0]
        rows.append(
            {
                "family": family,
                "split": split,
                "premise": premise,
                "claim": claim,
                "label": label,
                "label_rationale": rationale,
                "origin": "constructed",
                "prediction": prediction.label,
                "score": prediction.score,
            }
        )
    output = {
        "schema_version": "phase4-nli-challenge-v1",
        "panel_sha256": sha256(json.dumps(PANEL).encode()).hexdigest(),
        "model": MODEL_ID,
        "revision": MODEL_REVISION,
        "examples": rows,
        "serving_threshold": None,
        "limitations": "Synthetic premise-level cases only. The conflicting bulletins must be combined by an answer-level policy before any acceptance.",
        "sweeps": {
            split: [
                summarize([row for row in rows if row["split"] == split], threshold)
                for threshold in THRESHOLDS
            ]
            for split in ("development", "evaluation")
        },
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes((json.dumps(output, sort_keys=True, indent=2) + "\n").encode())
    print(json.dumps(output["sweeps"]["evaluation"]))


if __name__ == "__main__":
    main()
