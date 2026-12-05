"""Replay post-execution signals and compare challenger models on development families."""

import asyncio
import json
import platform
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np
import sklearn
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline

from backend.app.adapters.contracts import Component, Registry
from backend.app.adapters.symbolic import Symbolic
from backend.app.execution.verification import (
    ArithmeticCheck,
    Status,
    normalize_exact_answer,
    verify_arithmetic,
)
from backend.app.schemas import SymbolicInput, SymbolicOutput

TASKS = Path("benchmarks/datasets/neuroroute-150-v1/development-tasks.jsonl")
OUTCOMES = Path("artifacts/phase2b/development-outcomes-v1.jsonl")
DESTINATION = Path("artifacts/phase4/v1")
SEED = 42


def load(path):
    data = path.read_bytes()
    return [json.loads(line) for line in data.splitlines()], sha256(data).hexdigest()


async def replay(tasks, outcomes, *, normalize_presentation=False):
    by_id = {task["id"]: task for task in tasks}
    if set(by_id) != {row["task_id"] for row in outcomes}:
        raise ValueError("development_panel_mismatch")
    registry = Registry(
        [
            Component(
                "symbolic",
                "isolated_cpu",
                "arithmetic",
                SymbolicInput,
                SymbolicOutput,
                Symbolic().execute,
            )
        ]
    )
    pending = []
    seen = set()
    group_splits = {}
    for row in outcomes:
        task = by_id[row["task_id"]]
        if task["split"] not in {"train", "validation"} or (
            task["split"],
            task["group"],
            task["category"],
        ) != (row["split"], row["group"], row["category"]):
            raise ValueError("invalid_development_scope")
        if group_splits.setdefault(task["group"], task["split"]) != task["split"]:
            raise ValueError("family_split_overlap")
        route = row["config"]["id"]
        key = (row["task_id"], route)
        if key in seen:
            raise ValueError("duplicate_development_outcome")
        seen.add(key)
        if route in {"qwen-fast", "qwen-strong"}:
            pending.append((task, row, route))

    for task, row, route in pending:
        result = row["run"].get("result") or {}
        answer = result.get("answer")
        if row["run"]["status"] != "completed" or not isinstance(answer, str):
            continue
        expression = task["symbolic"] or {}
        status, reason = Status.NOT_APPLICABLE, "no_arithmetic_contract"
        if expression.get("operation") == "arithmetic":
            status, reason = Status.UNSUPPORTED, "answer_outside_numeric_grammar"
            if 0 < len(answer.strip()) <= 160:
                finding = await verify_arithmetic(
                    ArithmeticCheck(
                        expression=expression["expression"],
                        answer=normalize_exact_answer(answer)
                        if normalize_presentation
                        else answer,
                    ),
                    registry,
                    asyncio.get_running_loop().time() + 10,
                )
                status, reason = finding.status, finding.reason
        yield {
            "schema_version": "post-execution-v1",
            "task_id": task["id"],
            "family": task["group"],
            "split": task["split"],
            "category": task["category"],
            "source_run": str(row["run"]["id"]),
            "answer_sha256": sha256(answer.encode()).hexdigest(),
            "features": {
                "route": route,
                "answer_length": len(answer),
                "truncated": (
                    "unknown"
                    if result.get("stop_reason") is None
                    else str(result["stop_reason"] == "length").lower()
                ),
                "arithmetic_status": status.value,
            },
            "reason": reason,
            "label": row["correct"],
        }


def score(labels, probabilities):
    predictions = probabilities >= 0.5
    tn, fp, fn, tp = (
        int(x)
        for x in confusion_matrix(labels, predictions, labels=[False, True]).ravel()
    )
    return {
        "accuracy": accuracy_score(labels, predictions),
        "balanced_accuracy": balanced_accuracy_score(labels, predictions),
        "precision": precision_score(labels, predictions, zero_division=0),
        "recall": recall_score(labels, predictions, zero_division=0),
        "f1": f1_score(labels, predictions, zero_division=0),
        "roc_auc": roc_auc_score(labels, probabilities)
        if len(set(labels)) == 2
        else None,
        "pr_auc_average_precision": average_precision_score(labels, probabilities)
        if len(set(labels)) == 2
        else None,
        "log_loss": log_loss(labels, probabilities, labels=[False, True]),
        "brier_score": brier_score_loss(labels, probabilities),
        "confusion_matrix": [[tn, fp], [fn, tp]],
        "false_acceptance_rate": fp / (fp + tn) if fp + tn else None,
        "false_rejection_rate": fn / (fn + tp) if fn + tp else None,
        "support": len(labels),
    }


def risk_coverage(labels, probabilities):
    """Sweep predictions at tied score boundaries without using labels to rank."""
    points = []
    for threshold in sorted(set(probabilities), reverse=True):
        selected = probabilities >= threshold
        accepted = int(selected.sum())
        correct = int(labels[selected].sum())
        points.append(
            {
                "threshold": float(threshold),
                "coverage": accepted / len(labels),
                "selective_risk": (accepted - correct) / accepted,
                "accepted": accepted,
                "false_acceptances": accepted - correct,
            }
        )
    return points


def compare(rows, *, include_risk_coverage=False):
    features = [row["features"] for row in rows]
    y = np.array([row["label"] for row in rows], dtype=bool)
    groups = np.array([row["family"] for row in rows])
    models = {
        "logistic_regression": LogisticRegression(
            C=0.25, max_iter=500, random_state=SEED
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=64, max_depth=3, min_samples_leaf=10, random_state=SEED
        ),
        "gradient_boosting": GradientBoostingClassifier(
            n_estimators=40, max_depth=2, min_samples_leaf=10, random_state=SEED
        ),
    }
    probabilities = {name: np.zeros(len(rows)) for name in ("empirical", *models)}
    splits = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    fold_support = []
    for train, validation in splits.split(features, y, groups):
        if set(groups[train]) & set(groups[validation]):
            raise ValueError("group_leakage")
        fold_support.append(
            {
                "training_families": len(set(groups[train])),
                "validation_families": len(set(groups[validation])),
                "validation_rows": len(validation),
            }
        )
        probabilities["empirical"][validation] = y[train].mean()
        for name, model in models.items():
            pipeline = make_pipeline(DictVectorizer(sparse=False), model)
            pipeline.fit([features[index] for index in train], y[train])
            probabilities[name][validation] = pipeline.predict_proba(
                [features[index] for index in validation]
            )[:, 1]
    accepted = np.array(
        [
            row["features"]["arithmetic_status"] == "verified"
            and row["features"]["truncated"] != "true"
            for row in rows
        ]
    )
    metrics = {
        name: {
            "overall": score(y, predicted),
            "by_category": {
                category: score(y[mask], predicted[mask])
                for category in sorted({row["category"] for row in rows})
                if (
                    mask := np.array([row["category"] == category for row in rows])
                ).any()
            },
            "calibration_bins": [
                {
                    "count": int(mask.sum()),
                    "mean_estimate": float(predicted[mask].mean()),
                    "observed_correct": float(y[mask].mean()),
                }
                for lo, hi in (
                    (0, 0.2),
                    (0.2, 0.4),
                    (0.4, 0.6),
                    (0.6, 0.8),
                    (0.8, 1.01),
                )
                if (mask := (predicted >= lo) & (predicted < hi)).any()
            ],
        }
        for name, predicted in probabilities.items()
    }
    if include_risk_coverage:
        for name, predicted in probabilities.items():
            metrics[name]["risk_coverage"] = risk_coverage(y, predicted)
    return {
        "selection": "conservative_verification",
        "learned_estimator_promoted": False,
        "calibration": "raw_grouped_oof_diagnostics_only",
        "folds": fold_support,
        "model_parameters": {
            name: model.get_params() for name, model in models.items()
        },
        "probability_challengers": metrics,
        "deterministic_policy": {
            "accepted": int(accepted.sum()),
            "correct_accepted": int((accepted & y).sum()),
            "false_accepts": int((accepted & ~y).sum()),
            "correct_abstentions": int((~accepted & ~y).sum()),
            "incorrect_abstentions": int((~accepted & y).sum()),
            "coverage": float(accepted.mean()),
            "accepted_answer_accuracy": float(y[accepted].mean())
            if accepted.any()
            else None,
        },
    }


def historical_fixed_comparison(outcomes):
    routes = ("qwen-fast", "qwen-strong")
    panel = {
        (row["task_id"], row["config"]["id"]): row
        for row in outcomes
        if row["config"]["id"] in routes
    }
    task_ids = sorted({task for task, _ in panel})
    selected = {route: [panel[task, route] for task in task_ids] for route in routes}
    summaries = {}
    for route, records in selected.items():
        timing = [
            row["run"]["run_wall_ms"]
            for row in records
            if row["run"].get("run_wall_ms") is not None
        ]
        attempts = [
            attempt["telemetry"] for row in records for attempt in row["attempts"]
        ]
        token_counts = [
            telemetry["output_tokens"]
            for telemetry in attempts
            if telemetry.get("output_tokens") is not None
        ]
        summaries[route] = {
            "attempted_tasks": len(records),
            "correct_tasks": sum(row["correct"] is True for row in records),
            "overall_accuracy": sum(row["correct"] is True for row in records)
            / len(records),
            "execution_failures": sum(
                row["run"]["status"] != "completed" for row in records
            ),
            "latency_observations": len(timing),
            "mean_recorded_run_ms": float(np.mean(timing)),
            "median_recorded_run_ms": float(np.median(timing)),
            "p95_recorded_run_ms": float(np.quantile(timing, 0.95)),
            "output_token_observations": len(token_counts),
            "recorded_output_tokens": sum(token_counts),
        }
    group_deltas = {}
    for task in task_ids:
        fast, strong = (panel[task, route] for route in routes)
        group_deltas.setdefault(fast["group"], []).append(
            int(strong["correct"] is True) - int(fast["correct"] is True)
        )
    deltas = np.array([np.mean(group) for group in group_deltas.values()])
    bootstrap = (
        np.random.default_rng(SEED).choice(deltas, (5000, len(deltas))).mean(axis=1)
    )
    return {
        "provenance": "recorded_phase2b_development_outcomes",
        "interpretation": "Historical fixed-route timings are observational.",
        "routes": summaries,
        "strong_minus_fast_paired_family_accuracy": float(deltas.mean()),
        "paired_family_bootstrap_interval": [
            float(bound) for bound in np.quantile(bootstrap, (0.025, 0.975))
        ],
        "paired_family_count": len(deltas),
        "seed": SEED,
    }


async def main():
    start = perf_counter()
    tasks, task_digest = load(TASKS)
    outcomes, outcome_digest = load(OUTCOMES)
    rows = [row async for row in replay(tasks, outcomes)]
    DESTINATION.mkdir(parents=True, exist_ok=True)
    dataset = "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows).encode()
    (DESTINATION / "verification-development.jsonl").write_bytes(dataset)
    metrics = compare(rows)
    report = {
        "schema_version": "phase4-development-v1",
        "seed": SEED,
        "software": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
        },
        "platform": platform.platform(),
        "timing_seconds": perf_counter() - start,
        "task_sha256": task_digest,
        "outcome_sha256": outcome_digest,
        "dataset_sha256": sha256(dataset).hexdigest(),
        "historical_fixed_route_context": historical_fixed_comparison(outcomes),
        "tasks_with_answers": len({row["task_id"] for row in rows}),
        "families_with_answers": len({row["family"] for row in rows}),
        "observations": len(rows),
        "verification_counts": dict(
            Counter(row["features"]["arithmetic_status"] for row in rows)
        ),
        **metrics,
    }
    encoded = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()
    (DESTINATION / "reliability-comparison.json").write_bytes(encoded)
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "observations",
                    "verification_counts",
                    "deterministic_policy",
                )
            }
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
