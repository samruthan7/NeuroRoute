"""Development metrics, failure audit, feature overhead and offline routing."""

import re
from collections import Counter
from statistics import median
from time import perf_counter

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    mean_absolute_error,
    median_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
)

from backend.app.schemas import GenerationOutput
from benchmarks.runner.phase2b import PROBES
from ml.collect.phase2a import FULL_OUTPUT, OUTPUT, Outcome
from ml.collect.pilot import ROUTES, normalized
from ml.prepare.phase2a import SPANS, Task, checksum, number, read_rows
from ml.train.phase2b_features import FeatureInput, extract, symbolic_eligible
from ml.train.phase2b_models import SEED


def classification(y: pd.Series, p: np.ndarray) -> dict:
    guess = p >= 0.5
    positives = int(y.sum())
    both = y.nunique() > 1
    return {
        "n": len(y),
        "positive": positives,
        "negative": len(y) - positives,
        "accuracy": accuracy_score(y, guess),
        "balanced_accuracy": balanced_accuracy_score(y, guess) if both else None,
        "precision": precision_score(y, guess) if guess.any() else None,
        "recall": recall_score(y, guess) if positives else None,
        "f1": f1_score(y, guess) if positives or guess.any() else None,
        "roc_auc": roc_auc_score(y, p) if both else None,
        "pr_auc_average_precision": average_precision_score(y, p) if both else None,
        "log_loss": log_loss(y, p, labels=[0, 1]),
        "brier": brier_score_loss(y, p),
        "confusion_tn_fp_fn_tp": confusion_matrix(y, guess, labels=[0, 1])
        .ravel()
        .tolist(),
    }


def regression(y: pd.Series, p: np.ndarray) -> dict:
    return {
        "n": len(y),
        "mae_ms": mean_absolute_error(y, p),
        "rmse_ms": root_mean_squared_error(y, p),
        "median_absolute_error_ms": median_absolute_error(y, p),
        "r2": r2_score(y, p) if len(y) > 1 and y.nunique() > 1 else None,
        "budget_errors": {
            str(budget): {
                "false_feasible": int(((p <= budget) & (y > budget)).sum()),
                "false_infeasible": int(((p > budget) & (y <= budget)).sum()),
                "actual_over_budget": int((y > budget).sum()),
            }
            for budget in (2000, 5000, 10000, 90000)
        },
    }


def evaluation(
    data: pd.DataFrame, predicted: np.ndarray, task: str, strata: tuple[str, ...]
) -> dict:
    metric = classification if task == "correctness" else regression
    target = "correct" if task == "correctness" else "wall_ms"
    result = {"all": metric(data[target], predicted)}
    for name in strata:
        result[name] = {}
        for value in sorted(data[name].unique()):
            mask = data[name] == value
            result[name][value] = metric(data.loc[mask, target], predicted[mask])
    return result


def uncertainty(
    data: pd.DataFrame, selected: np.ndarray, baseline: np.ndarray, task: str
) -> dict:
    groups = [
        np.flatnonzero(data["group"].to_numpy() == group)
        for group in sorted(set(data["group"]))
    ]
    rng = np.random.default_rng(SEED)
    target = data["correct" if task == "correctness" else "wall_ms"].to_numpy()
    if task == "correctness":
        pred = np.clip(selected, 1e-15, 1 - 1e-15)
        ref = np.clip(baseline, 1e-15, 1 - 1e-15)
        errors = -(target * np.log(pred) + (1 - target) * np.log1p(-pred))
        reference = -(target * np.log(ref) + (1 - target) * np.log1p(-ref))
    else:
        errors, reference = abs(target - selected), abs(target - baseline)
    samples = []
    for _ in range(1000):
        indices = np.concatenate(
            [groups[i] for i in rng.integers(len(groups), size=len(groups))]
        )
        samples.append([errors[indices].mean(), (errors - reference)[indices].mean()])
    intervals = np.quantile(samples, [0.025, 0.975], axis=0)
    return {
        "method": "paired family bootstrap, percentile 95%, 1000 resamples",
        "groups": len(groups),
        "selected_loss_interval": intervals[:, 0].tolist(),
        "selected_minus_baseline_interval": intervals[:, 1].tolist(),
    }


REVIEWED_OUTCOMES_SHA256 = (
    "a50f1f6d08c013d5f5596a9e45679d019021676122b777bd55b44540a81e7566"
)
# Reviewed content-equivalent alternate answers in this exact checkpoint.
REVIEWED_FORMAT = {
    "batch-count-03/qwen-fast",
    "linear-04/qwen-fast",
    "solar-order-01/qwen-fast",
    "solar-order-01/qwen-strong",
    "solar-order-03/qwen-strong",
    "solar-order-05/qwen-fast",
    "water-cycle-01/qwen-strong",
    "water-cycle-03/qwen-strong",
    "water-cycle-04/qwen-strong",
}
REVIEWED_MATH_ERROR = {
    "linear-05/qwen-fast",
    "polynomial-value-02/qwen-fast",
    "fraction-equation-01/qwen-fast",
    "fraction-equation-01/qwen-strong",
    "fraction-equation-02/qwen-fast",
    "fraction-equation-03/qwen-fast",
    "fraction-equation-04/qwen-fast",
    "fraction-equation-05/qwen-fast",
    "graph-03/qwen-fast",
}
REVIEWED_MISSING_ANSWER = {
    "graph-01/qwen-fast",
    "graph-02/qwen-fast",
    "graph-05/qwen-fast",
}


def audit(tasks: dict[str, Task], panel: dict[str, Outcome]) -> dict:
    """Apply the mechanical checks plus a separate review pinned to the scored panel."""
    reviewed = checksum(FULL_OUTPUT) == REVIEWED_OUTCOMES_SHA256
    records = []
    category_counts: dict[str, Counter] = {
        split: Counter() for split in ("train", "validation")
    }
    for task in tasks.values():
        category_counts[task.split][task.category] += 1
        for route in ROUTES:
            outcome = panel[f"{task.id}/{route}"]
            assert outcome.run is not None
            result = outcome.run.result
            telemetry = outcome.attempts[-1].telemetry if outcome.attempts else None
            reason = "execution_failure"
            secondary = None
            if isinstance(result, GenerationOutput):
                answer = result.answer.strip()
                if outcome.correct:
                    reason, secondary = "primary_pass", True
                elif task.scorer == "citation":
                    content = normalized(SPANS.sub("", answer)).rstrip(".")
                    reference = normalized(SPANS.sub("", task.expected)).rstrip(".")
                    if content == reference:
                        reason, secondary = "citation_compliance", True
                    else:
                        reason = "semantic_or_citation_unresolved"
                elif task.scorer == "number":
                    actual = number(answer)
                    unwrapped = re.fullmatch(
                        r"(?is)(?:x\s*=\s*)?(?:\*\*|\$)?([+-]?\d+(?:\s*/\s*\d+|\.\d+)?)(?:\*\*|\$)?[.!]?",
                        answer,
                    )
                    if unwrapped and number(unwrapped[1]) == number(task.expected):
                        reason, secondary = "numeric_format_compliance", True
                    elif actual is not None:
                        reason, secondary = "mathematical_error", False
                    else:
                        reason = "math_or_format_unresolved"
                elif normalized(answer).rstrip(".!?") == normalized(
                    task.expected
                ).rstrip(".!?"):
                    reason, secondary = (
                        "instruction_compliance"
                        if task.category == "instruction_following"
                        else "text_format_compliance",
                        True,
                    )
                else:
                    reason = (
                        "instruction_content_unresolved"
                        if task.category == "instruction_following"
                        else "semantic_unresolved"
                    )
            if reviewed and reason.endswith("unresolved"):
                key = f"{task.id}/{route}"
                if key in REVIEWED_FORMAT:
                    reason, secondary = "text_or_numeric_format_compliance", True
                elif key in REVIEWED_MATH_ERROR:
                    reason, secondary = "mathematical_error", False
                elif key in REVIEWED_MISSING_ANSWER:
                    reason, secondary = "no_final_answer", False
                elif reason == "semantic_or_citation_unresolved":
                    expected_citations = SPANS.findall(normalized(task.expected))
                    actual_citations = SPANS.findall(normalized(result.answer))
                    if key in {
                        "studio-license-05/qwen-fast",
                        "garden-rules-05/qwen-fast",
                    }:
                        reason, secondary = "citation_identifier_or_placement", True
                    elif actual_citations == expected_citations:
                        reason, secondary = "citation_supported_format_variant", True
                elif reason == "instruction_content_unresolved":
                    reason, secondary = "instruction_content_error", False
                elif reason == "semantic_unresolved":
                    reason, secondary = "semantic_content_error", False
            records.append(
                {
                    "task_id": task.id,
                    "route": route,
                    "split": task.split,
                    "category": task.category,
                    "primary": outcome.evaluation,
                    "secondary_content_match": secondary,
                    "diagnosis": reason,
                    "stop_reason": result.stop_reason
                    if isinstance(result, GenerationOutput)
                    else None,
                    "output_tokens": telemetry.output_tokens if telemetry else None,
                    "hit_token_cap": bool(
                        telemetry
                        and telemetry.output_tokens is not None
                        and telemetry.output_tokens >= 256
                    ),
                    "execution_error": outcome.run.error_code,
                    "attempts": len(outcome.attempts),
                    "timeout_attempts": sum(
                        a.telemetry.timeout_count for a in outcome.attempts
                    ),
                }
            )
    duration = sum(o.collector_seconds or 0 for o in panel.values())
    original_tasks = {row["task_id"] for row in read_rows(OUTPUT)}
    new_runs = [o for o in panel.values() if o.run and o.task_id not in original_tasks]
    new_duration = sum(o.collector_seconds or 0 for o in new_runs)
    new_snapshots = [o.run for o in new_runs if o.run is not None]
    elapsed = (
        max(r.finished_at for r in new_snapshots if r.finished_at)
        - min(r.created_at for r in new_snapshots)
    ).total_seconds()
    return {
        "version": "development-content-review-v1"
        if reviewed
        else "mechanical-content-audit-v1",
        "reviewed_outcomes_sha256": REVIEWED_OUTCOMES_SHA256 if reviewed else None,
        "review_method": "model-assisted inspection against existing development keys; no independent annotator"
        if reviewed
        else None,
        "secondary_content_matches": sum(
            row["secondary_content_match"] is True for row in records
        ),
        "secondary_content_errors": sum(
            row["secondary_content_match"] is False for row in records
        ),
        "secondary_content_unavailable": sum(
            row["secondary_content_match"] is None for row in records
        ),
        "rows": records,
        "diagnoses": dict(Counter(row["diagnosis"] for row in records)),
        "stop_reasons": dict(Counter(str(row["stop_reason"]) for row in records)),
        "caps": sum(row["hit_token_cap"] for row in records),
        "timeout_attempts": sum(row["timeout_attempts"] for row in records),
        "execution_errors": dict(
            Counter(
                row["execution_error"]
                for row in records
                if row["execution_error"] is not None
            )
        ),
        "max_output_tokens_observed": max(
            (r["output_tokens"] or 0 for r in records), default=0
        ),
        "coverage": {k: dict(v) for k, v in category_counts.items()},
        "outcome_counts": {
            route: dict(
                Counter(o.evaluation for o in panel.values() if o.config.id == route)
            )
            for route in (*ROUTES, "symbolic")
        },
        "throughput": {
            "full_collector_seconds_summed": duration,
            "full_executions": sum(o.run is not None for o in panel.values()),
            "new_collector_seconds_summed": new_duration,
            "new_executions": len(new_runs),
            "new_pass_window_seconds": elapsed,
            "new_outcomes_per_minute_summed": len(new_runs) * 60 / new_duration,
            "new_outcomes_per_minute_window": len(new_runs) * 60 / elapsed,
        },
    }


def overhead(tasks: dict[str, Task]) -> dict:
    rows = read_rows(PROBES)
    inputs = [FeatureInput(text=t.prompt, route="qwen-fast") for t in tasks.values()]
    timings = []
    for _ in range(20):
        for value in inputs:
            start = perf_counter()
            extract(value)
            timings.append((perf_counter() - start) * 1000)
    pairs = []
    for route_index, route in enumerate(ROUTES):
        for repeat in (1, 2):

            def get(name: str, candidate: str, index: int) -> dict:
                return next(
                    r
                    for r in rows
                    if (r["name"], r["route"], r["repeat"]) == (name, candidate, index)
                )

            before = get("embedding-baseline", route, repeat)
            embed = get("embedding-single", "minilm", repeat + 2 * route_index)
            after = get("embedding-after", route, repeat)

            def timing(row: dict) -> dict:
                return row["attempts"][-1]["telemetry"] if row["attempts"] else {}

            before_t, embed_t, after_t = map(timing, (before, embed, after))
            model = before_t.get("model")
            pre, post = embed_t.get("resident_before"), embed_t.get("resident_after")
            old_ms = before["run"]["run_wall_ms"]
            new_ms = after["run"]["run_wall_ms"]
            embed_ms = embed["run"]["run_wall_ms"]
            pairs.append(
                {
                    "route": route,
                    "task_id": before["task_ids"][0],
                    "embed_resident_before": pre,
                    "embed_resident_after": post,
                    "baseline_qwen_resident_before": before_t.get("resident_before"),
                    "post_embedding_qwen_resident_before": after_t.get(
                        "resident_before"
                    ),
                    "eviction_observed": (model in pre and model not in post)
                    if model and pre is not None and post is not None
                    else None,
                    "embedding_run_wall_ms": embed_ms,
                    "embedding_collector_ms": embed["collector_ms"],
                    "embedding_provider_load_ms": (embed_t["load_ns"] / 1e6)
                    if embed_t.get("load_ns") is not None
                    else None,
                    "baseline_qwen_wall_ms": old_ms,
                    "post_embedding_qwen_wall_ms": new_ms,
                    "baseline_qwen_load_ns": before_t.get("load_ns"),
                    "post_embedding_qwen_load_ns": after_t.get("load_ns"),
                    "baseline_plus_embed_delta_ms": embed_ms + new_ms - old_ms
                    if None not in (old_ms, new_ms, embed_ms)
                    else None,
                    "status": {
                        r["name"]: r["run"]["status"] for r in (before, embed, after)
                    },
                }
            )
    return {
        "lexical_extract_median_ms": median(timings),
        "lexical_extract_p90_ms": float(np.quantile(timings, 0.90)),
        "lexical_measurements": len(timings),
        "pairs": pairs,
        "batch_run_wall_ms": [
            r["run"]["run_wall_ms"] for r in rows if r["name"] == "embedding-batch"
        ],
    }


def simulation(
    tasks: dict[str, Task], panel: dict[str, Outcome], predictions: dict
) -> dict:
    rows = []
    for task in tasks.values():
        if task.split != "validation":
            continue
        eligible = [*ROUTES]
        if symbolic_eligible(task.symbolic):
            eligible.append("symbolic")
        observed = {route: panel[f"{task.id}/{route}"] for route in eligible}

        def wall(route: str, observed: dict[str, Outcome] = observed) -> float:
            run = observed[route].run
            return (
                float("inf")
                if run is None or run.run_wall_ms is None
                else run.run_wall_ms
            )

        correct = [r for r, o in observed.items() if o.correct is True]
        scores = {r: predictions[f"{task.id}/{r}"] for r in ROUTES}
        chosen_llm = max(
            ROUTES, key=lambda r: (scores[r]["probability"], -scores[r]["predicted_ms"])
        )
        symbol = "symbolic" in eligible
        decisions = {
            "fixed_fast": ROUTES[0],
            "fixed_strong": ROUTES[1],
            "rule_based": "symbolic" if symbol else ROUTES[0],
            "learned_development": "symbolic" if symbol else chosen_llm,
            "oracle": min(correct, key=wall) if correct else None,
        }
        rows.append(
            {
                "task_id": task.id,
                "eligible": eligible,
                "predictions": scores,
                "decisions": {
                    key: {
                        "route": r,
                        "correct": bool(r and observed[r].correct is True),
                        "observed_ms": wall(r) if r and np.isfinite(wall(r)) else None,
                    }
                    for key, r in decisions.items()
                },
            }
        )
    return {
        "rows": rows,
        "candidate_state": "hypothetical Qwen 1.5B resident for both candidates",
        "observed_wall_source": "historical primary model-grouped runs",
        "summary": {
            key: {
                "correct": sum(r["decisions"][key]["correct"] for r in rows),
                "abstentions": sum(r["decisions"][key]["route"] is None for r in rows),
                "route_counts": dict(
                    Counter(r["decisions"][key]["route"] or "abstained" for r in rows)
                ),
                "mean_observed_wall_ms": float(np.mean(values))
                if (
                    values := [
                        r["decisions"][key]["observed_ms"]
                        for r in rows
                        if r["decisions"][key]["observed_ms"] is not None
                    ]
                )
                else None,
                "observed_wall_n": len(values),
            }
            for key in rows[0]["decisions"]
        },
    }
