"""Reproduce Phase 2C evidence without invoking any execution provider."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from ml.collect.pilot import ROUTES as QWEN
from ml.evaluate.phase2c_estimators import Latency, calibration, logits, scores
from ml.evaluate.phase2c_policy import (
    PROFILES,
    ROUTES,
    Estimate,
    Request,
    Weights,
    compute_proxy,
    decide,
    features,
    frontier,
    symbolic_eligible,
)
from ml.train.phase2b import load_local, write_json
from ml.train.phase2b_data import development, matrices
from ml.train.phase2b_features import ROUTE_MODELS
from ml.train.phase2b_models import prediction

SOURCE = Path("artifacts/phase2b/models-v1")
VERSION = "phase2c-v1"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_calibrator(artifact_dir: Path, trusted_sha256: str):
    """Load only a local sigmoid with an independently trusted checksum."""
    path = artifact_dir / "sigmoid.joblib"
    if sha(path) != trusted_sha256:
        raise ValueError("Calibration artifact checksum mismatch")
    return joblib.load(path)


def load_latency(artifact_dir: Path, trusted_config: dict, trusted_warm_sha256: str):
    """Restore a fitted estimator from trusted local Phase 2B and 2C artifacts."""
    path = artifact_dir / "warm-execution.joblib"
    if trusted_config["version"] != VERSION or sha(path) != trusted_warm_sha256:
        raise ValueError("Latency artifact version or checksum mismatch")
    learned = load_local("latency", trusted_config["source_models"]["latency"])
    return Latency(
        learned,
        joblib.load(path),
        trusted_config["latency_training_cells"],
        trusted_config["latency_overrides"],
    )


def condition(row):
    if row.residency != "switch":
        return row.residency
    return (
        "peer-switch"
        if any(
            model in (row.resident_before or ())
            for route, model in ROUTE_MODELS.items()
            if route != row.route
        )
        else "other-switch"
    )


def errors(rows):
    return {
        name: {"n": len(rows), "mae_ms": absolute_error_mean(rows, name)}
        for name in ("learned", "empirical", "hybrid")
    }


def absolute_error_mean(rows, name):
    return (
        float(np.mean([abs(row[name] - row["actual_ms"]) for row in rows]))
        if rows
        else None
    )


def charts(output, metrics, summaries):
    colors = {"raw": "#265aab", "sigmoid": "#ad3b25"}
    for key, series in metrics.items():
        if not key.startswith("validation"):
            continue
        marks = []
        for method, card in series.items():
            for bucket in card["bins"]:
                if bucket["n"]:
                    x = 56 + 340 * bucket["mean_probability"]
                    y = 385 - 340 * bucket["fraction_positive"]
                    marks.append(
                        f'<circle cx="{x}" cy="{y}" r="5" fill="{colors[method]}"><title>{method}, n={bucket["n"]}</title></circle>'
                    )
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="465" height="455" role="img" aria-label="{key} reliability diagram">
<rect width="465" height="455" fill="white"/>
<text x="56" y="24">{key} reliability</text>
<path d="M56 45V385H396" fill="none" stroke="#222"/>
<path d="M56 385L396 45" stroke="#aaa" stroke-dasharray="4 4"/>
<g font-size="12"><text x="41" y="49">1</text><text x="41" y="389">0</text><text x="392" y="403">1</text>
<text x="143" y="423">Mean predicted probability</text><text transform="translate(20 282) rotate(-90)">Observed fraction correct</text>
<text x="80" y="449" fill="{colors["raw"]}">Raw</text><text x="155" y="449" fill="{colors["sigmoid"]}">Sigmoid</text></g>
{"".join(marks)}</svg>'''
        (output / f"reliability-{key}.svg").write_text(svg, encoding="utf-8")
    points = [
        (name, row)
        for name, row in summaries.items()
        if row["predicted_mean_ms"] is not None
    ]
    max_ms = max(row["predicted_mean_ms"] for _, row in points)
    labels = []
    for i, (name, row) in enumerate(points, 1):
        x = 56 + 340 * row["predicted_mean_ms"] / max_ms
        y = 385 - 340 * row["correctness"]
        labels.append(
            f'<circle cx="{x}" cy="{y}" r="4" fill="#265aab"><title>{name}</title></circle>'
        )
        labels.append(f'<text x="{x + 5}" y="{y - 4}" font-size="10">{i}</text>')
        labels.append(
            f'<text x="420" y="{42 + 17 * i}" font-size="11">{i}. {name}</text>'
        )
    (output / "policy-tradeoffs.svg").write_text(
        f"""<svg xmlns="http://www.w3.org/2000/svg" width="680" height="480" role="img" aria-label="Development policy sensitivity">
<rect width="680" height="480" fill="white"/><text x="56" y="24">Development policy sensitivity</text>
<path d="M56 45V385H396" fill="none" stroke="#222"/><text x="38" y="50">1</text><text x="38" y="389">0</text>
<text x="50" y="403">0</text><text x="363" y="403">{max_ms:.0f}</text>
<text x="135" y="425">Predicted mean latency (ms)</text><text transform="translate(20 268) rotate(-90)">Correctness per task</text>
{"".join(labels)}</svg>""",
        encoding="utf-8",
    )


def estimate_symbolic(rows):
    successes = sum(row.correct is True for row in rows)
    assert successes == len(rows) and rows
    return {
        "n": len(rows),
        "successes": successes,
        "posterior_mean": (successes + 1) / (len(rows) + 2),
        "iid_beta_95_interval": [q ** (1 / (successes + 1)) for q in (0.025, 0.975)],
        "latency_ms": median(row.run.run_wall_ms for row in rows),
        "budget_latency_ms": max(row.run.run_wall_ms for row in rows),
    }


def infer_candidates(
    request,
    classifier,
    calibrator,
    latency,
    symbolic,
    use_sigmoid,
    model_ids,
    timings=None,
    breakdown=None,
):
    values = {}
    for route in QWEN:
        if (
            route not in request.available
            or route not in request.allowed
            or route not in request.capable
        ):
            continue
        start = perf_counter_ns()
        row = features(request, route)
        feature_ns = perf_counter_ns() - start
        # The fitted models were measured at the registered 256-token cap only.
        # Use that cap for latency and abstain on correctness under an altered cap.
        model_row = {**row, "output_limit": 256}
        raw = calibrated = None
        correctness_start = perf_counter_ns()
        if classifier is not None and request.max_output_tokens == 256:
            raw = float(
                prediction(classifier, pd.DataFrame([model_row]), "correctness")[0]
            )
            if calibrator is not None:
                calibrated = float(calibrator.predict_proba(logits([raw]))[0, 1])
        latency_start = perf_counter_ns()
        method, latency_ms, envelope = "unavailable", None, None
        if latency is not None:
            predictions = latency.predict(model_row, request.queue_wait_ms)
            method, envelope = latency.selected(
                model_row,
                predictions,
                request.queue_wait_ms,
            )
            latency_ms = predictions[method]
        if breakdown is not None:
            breakdown.append(
                (
                    latency_start - correctness_start if raw is not None else None,
                    perf_counter_ns() - latency_start if latency is not None else None,
                )
            )
        values[route] = Estimate(
            raw,
            calibrated,
            calibrated if use_sigmoid else raw,
            ("sigmoid" if calibrated is not None else "unavailable")
            if use_sigmoid
            else ("raw" if raw is not None else "unavailable"),
            latency_ms,
            method,
            envelope,
            compute_proxy(row),
            row["condition"],
            request.max_output_tokens,
            "/".join(
                model_ids[name] if model is not None else "unavailable"
                for name, model in (("correctness", classifier), ("latency", latency))
            ),
        )
        if timings is not None:
            timings.append((feature_ns, perf_counter_ns() - start - feature_ns))
    if symbolic and symbolic_eligible(request.symbolic):
        values["symbolic"] = Estimate(
            correctness=symbolic["posterior_mean"],
            method="symbolic-beta-uniform",
            latency=symbolic["latency_ms"],
            latency_estimator="symbolic-training-median",
            budget_latency=symbolic["budget_latency_ms"],
            compute=0.0,
            condition="cpu",
            output_cap=0,
            model_version=VERSION,
        )
    return values


def summarize(records):
    chosen = [r for r in records if r["route"]]
    observed = [r["observed_ms"] for r in chosen if r["observed_ms"] is not None]
    predicted = [r["predicted_ms"] for r in chosen if r["predicted_ms"] is not None]
    costs = [r["compute"] for r in chosen if r["compute"] is not None]
    n = len(records)
    return {
        "n": n,
        "correct": sum(r["correct"] for r in chosen),
        "correctness": sum(r["correct"] for r in chosen) / n,
        "coverage": len(chosen) / n,
        "abstention": (n - len(chosen)) / n,
        "strong_rate": sum(r["route"] == "qwen-strong" for r in chosen) / n,
        "symbolic_rate": sum(r["route"] == "symbolic" for r in chosen) / n,
        "predicted_mean_ms": float(np.mean(predicted)) if predicted else None,
        "observed_mean_ms": float(np.mean(observed)) if observed else None,
        "observed_median_ms": median(observed) if observed else None,
        "observed_n": len(observed),
        "predicted_n": len(predicted),
        "mean_compute": float(np.mean(costs)) if costs else None,
        "predicted_budget_violations": sum(r["predicted_violation"] for r in chosen),
        "observed_budget_violations": sum(r["actual_violation"] for r in chosen),
        "observed_budget_comparable": sum(r["actual_comparable"] for r in chosen),
    }


def replay(
    tasks,
    panel,
    classifier,
    calibrator,
    latency,
    symbolic,
    use_sigmoid,
    scales,
    model_ids,
):
    records, examples, timings = {}, [], []
    for task in tasks:
        eligible = symbolic_eligible(task.symbolic)
        # Use one common pre-route context, the recorded fast-route starting state.
        fast = panel[f"{task.id}/qwen-fast"]
        resident = fast.attempts[0].telemetry.resident_before
        request = Request(
            text=task.prompt,
            symbolic=task.symbolic,
            resident_models=resident,
            available=frozenset(ROUTES),
        )
        values = infer_candidates(
            request,
            classifier,
            calibrator,
            latency,
            symbolic,
            use_sigmoid,
            model_ids,
            timings,
        )
        rule = decide(
            request, values, PROFILES["balanced"], *scales, capability_first=True
        )["selected"]
        raw_choice = max(QWEN, key=lambda route: values[route].raw)
        calibrated_choice = max(QWEN, key=lambda route: values[route].calibrated)
        available = QWEN + (("symbolic",) if eligible else ())
        oracle = next(
            (
                route
                for route in available
                if panel[f"{task.id}/{route}"].correct is True
            ),
            available[0],
        )
        choices = {
            "fixed-fast": QWEN[0],
            "fixed-strong": QWEN[1],
            "capability": rule,
            "raw-learned": "symbolic" if eligible else raw_choice,
            "sigmoid-learned": "symbolic" if eligible else calibrated_choice,
            "oracle": oracle,
        }
        variants = {
            "multi-objective": (request, values, PROFILES["balanced"], False),
            "hybrid": (request, values, PROFILES["balanced"], True),
            **{
                name: (request, values, weights, False)
                for name, weights in PROFILES.items()
                if name != "balanced"
            },
            "cost-off": (request, values, Weights(alpha=1, beta=0.12, gamma=0), False),
            "llm-only": (
                request.model_copy(update={"allowed": frozenset(QWEN)}),
                values,
                PROFILES["balanced"],
                False,
            ),
        }
        variants["min-correctness"] = (
            request.model_copy(update={"min_correctness": 0.5}),
            values,
            PROFILES["balanced"],
            False,
        )
        variants["compute-budget"] = (
            request.model_copy(update={"max_compute": scales[1]}),
            values,
            PROFILES["balanced"],
            False,
        )
        for limit in (2000, 5000, 10000):
            variants[f"budget-{limit}"] = (
                request.model_copy(update={"max_latency_ms": limit}),
                values,
                PROFILES["balanced"],
                False,
            )
        for name, residency in (
            ("unknown-residency", None),
            ("strong-resident", (ROUTE_MODELS["qwen-strong"],)),
        ):
            alternate = request.model_copy(update={"resident_models": residency})
            alternate_values = infer_candidates(
                alternate,
                classifier,
                calibrator,
                latency,
                symbolic,
                use_sigmoid,
                model_ids,
            )
            variants[name] = (alternate, alternate_values, PROFILES["balanced"], False)
        for name in ("raw", "sigmoid"):
            alternate_values = infer_candidates(
                request,
                classifier,
                calibrator,
                latency,
                symbolic,
                name == "sigmoid",
                model_ids,
            )
            variants[f"{name}-balanced"] = (
                request,
                alternate_values,
                PROFILES["balanced"],
                False,
            )
        for name, (
            configuration,
            estimates,
            weights,
            prefer_symbolic,
        ) in variants.items():
            result = decide(
                configuration,
                estimates,
                weights,
                *scales,
                prefer_symbolic=prefer_symbolic,
            )
            choices[name] = result["selected"]
            if name == "multi-objective" or (
                name == "budget-2000" and result["selected"] is None
            ):
                examples.append({"task_id": task.id, "scenario": name, **result})
        for name, route in choices.items():
            configuration, estimates = (
                variants[name][:2] if name in variants else (request, values)
            )
            limit = configuration.max_latency_ms or 5000
            observed = panel[f"{task.id}/{route}"] if route else None
            wall = observed.run.run_wall_ms if observed and observed.run else None
            estimate = estimates.get(route, Estimate())
            comparable = (
                observed is not None
                and wall is not None
                and (
                    route == "symbolic"
                    or (
                        observed.attempts
                        and observed.attempts[0].telemetry.resident_before is not None
                        and configuration.resident_models is not None
                        and set(observed.attempts[0].telemetry.resident_before)
                        == set(configuration.resident_models)
                    )
                )
            )
            records.setdefault(name, []).append(
                {
                    "task_id": task.id,
                    "route": route,
                    "correct": bool(observed and observed.correct is True),
                    "observed_ms": wall,
                    "predicted_ms": estimate.latency,
                    "compute": estimate.compute,
                    "budget_ms": limit,
                    "predicted_violation": estimate.budget_latency is not None
                    and estimate.budget_latency > limit,
                    "actual_violation": bool(comparable and wall > limit),
                    "actual_comparable": bool(comparable),
                }
            )
    return records, examples, timings


def run(output):
    if output.exists() and any(output.iterdir()):
        raise ValueError("Choose an empty output directory")
    manifest, tasks, panel = development()
    primary, timings, evidence = matrices(manifest, tasks, panel, lexical_only=True)
    train, validation = (
        primary[primary.split == split].copy() for split in ("train", "validation")
    )
    assert set(train.group).isdisjoint(validation.group)
    cards = json.loads((SOURCE / "model-cards.json").read_text(encoding="utf-8"))
    model_ids = {
        name: card["selected_pipeline"]["sha256"] for name, card in cards.items()
    }
    classifier, latency_model = (
        load_local(name, model_ids[name]) for name in ("correctness", "latency")
    )
    calibrator, raw_oof, nested, fold = calibration(classifier, train)
    raw = prediction(classifier, validation, "correctness")
    calibrated = calibrator.predict_proba(logits(raw))[:, 1]
    validation = validation.assign(raw=raw, sigmoid=calibrated)
    reports = {
        "nested-training": {
            "raw": scores(train.correct, raw_oof),
            "sigmoid": scores(train.correct, nested),
        },
        **{
            f"validation{suffix}": {
                name: scores(frame.correct, frame[name]) for name in ("raw", "sigmoid")
            }
            for suffix, frame in [
                ("", validation),
                *[(f"-{name}", frame) for name, frame in validation.groupby("route")],
            ]
        },
    }
    use_sigmoid = all(
        reports["validation"]["sigmoid"][metric] < reports["validation"]["raw"][metric]
        for metric in ("brier", "log_loss")
    )
    timings["condition"] = timings.apply(condition, axis=1)
    fit = timings[timings.split == "train"].copy()
    latency = Latency.fit(latency_model, fit)
    latency_rows = []
    for row in timings[timings.split == "validation"].to_dict("records"):
        latency_rows.append(
            {
                "task_id": row["task_id"],
                "group": row["group"],
                "route": row["route"],
                "condition": row["condition"],
                "source": row["source"],
                "actual_ms": row["wall_ms"],
                **latency.predict(row),
            }
        )
    diagnostics = [r for r in latency_rows if r["source"] != "primary"]
    validation_timings = [r for r in latency_rows if r["source"] == "primary"]
    latency_report = {
        "validation": errors(validation_timings),
        "controlled": errors(diagnostics),
        "by_condition": {},
    }
    for subset_name, subset in (
        ("validation", validation_timings),
        ("controlled", diagnostics),
    ):
        latency_report["by_condition"][subset_name] = {
            f"{route}/{state}": errors(
                [r for r in subset if r["route"] == route and r["condition"] == state]
            )
            for route in QWEN
            for state in ("warm", "cold", "peer-switch", "other-switch", "unknown")
        }
    # Use empirical unless an alternative beats it by at least 50 ms on >=5
    # primary observations across three families. Probe cells are too sparse
    # to select a non-warm learned or hybrid override.
    for route in QWEN:
        for state in ("warm", "cold", "peer-switch", "other-switch"):
            rows = [
                r
                for r in validation_timings
                if r["route"] == route and r["condition"] == state
            ]
            cell = errors(rows)
            best = (
                min(cell, key=lambda name: cell[name]["mae_ms"])
                if rows
                else "empirical"
            )
            if (
                len(rows) >= 5
                and len({r["group"] for r in rows}) >= 3
                and state == "warm"
                and cell["empirical"]["mae_ms"] - cell[best]["mae_ms"] >= 50
            ):
                latency.methods[f"{route}/{state}"] = best
    symbolic = estimate_symbolic(
        [
            r
            for r in panel.values()
            if r.config.id == "symbolic" and r.split == "train" and r.run is not None
        ]
    )
    scales = (
        float(fit[fit.source == "primary"].wall_ms.median()),
        float(median(map(compute_proxy, train.to_dict("records")))),
    )
    predictions, examples, overhead = replay(
        [t for t in tasks.values() if t.split == "validation"],
        panel,
        classifier,
        calibrator,
        latency,
        symbolic,
        use_sigmoid,
        scales,
        model_ids,
    )
    summaries = {name: summarize(rows) for name, rows in predictions.items()}
    pairs = {}
    for name in ("raw-learned", "sigmoid-learned", "multi-objective", "hybrid"):
        paired = list(zip(predictions[name], predictions["capability"], strict=True))
        pairs[name] = {
            "counts": {
                label: sum((a["correct"], b["correct"]) == result for a, b in paired)
                for label, result in {
                    "both": (True, True),
                    "learned_only": (True, False),
                    "rule_only": (False, True),
                    "neither": (False, False),
                }.items()
            },
            "different_routes": [
                {
                    "task_id": a["task_id"],
                    "learned": a["route"],
                    "rule": b["route"],
                    "correct": [a["correct"], b["correct"]],
                }
                for a, b in paired
                if a["route"] != b["route"]
            ],
        }
    rule_card = summaries["capability"]
    hybrid_card = summaries["hybrid"]
    default = (
        "hybrid"
        if (
            hybrid_card["coverage"] == 1
            and hybrid_card["correct"] >= rule_card["correct"]
            and hybrid_card["predicted_mean_ms"]
            <= rule_card["predicted_mean_ms"] * 0.90
            and hybrid_card["mean_compute"] <= rule_card["mean_compute"]
        )
        else "capability"
    )
    configuration = {
        "version": VERSION,
        "selected_probability": "sigmoid" if use_sigmoid else "raw",
        "default_candidate": default,
        "experimental_challenger": "multi-objective",
        "profiles": {name: w.model_dump() for name, w in PROFILES.items()},
        "normalization": {
            "latency_ms": scales[0],
            "parameter_billion_tokens": scales[1],
            "source": "median completed primary training wall time and median training candidate CPU lexical parameter-token proxy",
        },
        "latency_overrides": latency.methods,
        "latency_training_cells": latency.cells,
        "latency_default": "empirical",
        "symbolic": symbolic,
        "source_models": model_ids,
    }
    output.mkdir(parents=True, exist_ok=True)
    joblib.dump(calibrator, output / "sigmoid.joblib")
    joblib.dump(latency.warm, output / "warm-execution.joblib")
    train.assign(raw_oof=raw_oof, nested_sigmoid=nested, fold=fold)[
        ["task_id", "group", "route", "correct", "fold", "raw_oof", "nested_sigmoid"]
    ].to_csv(output / "grouped-oof.csv", index=False)
    validation[["task_id", "group", "route", "correct", "raw", "sigmoid"]].to_csv(
        output / "calibration-validation.csv", index=False
    )
    payloads = {
        "policy-config.json": configuration,
        "calibration.json": reports,
        "latency.json": {**latency_report, "predictions": latency_rows},
        "policy-predictions.json": predictions,
        "policy-comparison.json": {
            "summaries": summaries,
            "paired": pairs,
            "accuracy_latency_frontier_full_coverage": frontier(
                {
                    name: (row["correctness"], -row["predicted_mean_ms"], 0.0)
                    for name, row in summaries.items()
                    if row["coverage"] == 1 and name != "oracle"
                }
            ),
        },
        "decision-examples.json": examples,
        "overhead.json": {
            name: {
                "n": len(overhead),
                "median_ms": float(np.median(samples)) / 1e6,
                "p90_ms": float(np.quantile(samples, 0.9)) / 1e6,
            }
            for name, samples in zip(
                ("lexical", "prediction"), zip(*overhead), strict=True
            )
        },
        "manifest.json": {
            "version": VERSION,
            "development_manifest_sha256": manifest,
            "evidence_sha256": {
                **evidence["evidence_sha256"],
                str(SOURCE / "model-cards.json"): sha(SOURCE / "model-cards.json"),
            },
            "training_groups": sorted(train.group.unique()),
            "validation_groups": sorted(validation.group.unique()),
            "panel_outcomes": len(panel),
            "held_out_outcomes": sum(r.split == "test" for r in panel.values()),
        },
    }
    for name, value in payloads.items():
        write_json(output / name, value)
    charts(output, reports, summaries)
    (output / "SHA256SUMS").write_text(
        "".join(f"{sha(path)}  {path.name}\n" for path in sorted(output.iterdir())),
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    with threadpool_limits(limits=1):
        run(parser.parse_args().output)


if __name__ == "__main__":
    main()
