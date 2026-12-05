"""Reproducible offline training and artifact export for Phase 2B."""

import argparse
import json
import os
import platform
import subprocess
import tempfile
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import Any

import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from benchmarks.runner.phase2b import ROOT
from ml.collect.phase2a import CANDIDATES
from ml.evaluate.phase2b import audit, evaluation, overhead, simulation, uncertainty
from ml.prepare.phase2a import VERSION, checksum
from ml.train.phase2b_data import development, matrices
from ml.train.phase2b_features import (
    EMBEDDING,
    LEXICAL,
    ROUTE,
    SCHEMA,
    STATE,
    FeatureInput,
    extract,
)
from ml.train.phase2b_models import SEED, columns, fit_candidates, loss, prediction

ARTIFACTS = ROOT / "models-v1"
ARTIFACT_VERSION = "phase2b-models-v1"
KINDS = ("correctness", "latency")
TOLERANCE = {"correctness": 0.01, "latency": 50.0}
FAMILY_ORDER = {"lexical": 0, "semantic": 1, "combined": 2}
ALGORITHM_ORDER = {
    "logistic": 0,
    "ridge": 0,
    "gradient_boosting": 1,
    "random_forest": 2,
}


def write_json(path: Path, value: object) -> None:
    def scalar(data: Any) -> Any:
        if isinstance(data, np.generic):
            return data.item()
        raise TypeError(f"Unsupported JSON value: {type(data).__name__}")

    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False, default=scalar)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )


def select(metrics: dict, kind: str) -> str:
    metric = "log_loss" if kind == "correctness" else "mae_ms"
    losses = {k: v["all"][metric] for k, v in metrics.items() if k != "baseline"}
    cutoff = min(losses.values()) + TOLERANCE[kind]

    def simplicity(key: str) -> tuple:
        family, algorithm = key.split("/")
        return FAMILY_ORDER[family], ALGORITHM_ORDER[algorithm], losses[key], key

    return min((k for k, value in losses.items() if value <= cutoff), key=simplicity)


def importance(model: Any, key: str, validation: pd.DataFrame, kind: str) -> dict:
    rng = np.random.default_rng(SEED)
    target = "correct" if kind == "correctness" else "wall_ms"
    features = model.named_steps["features"]
    estimator = model.named_steps["model"]
    coefficients = None
    if key.endswith("/logistic"):
        coefficients = dict(
            zip(features.get_feature_names_out(), estimator.coef_[0], strict=True)
        )
    groups = {
        "lexical": list(LEXICAL),
        "semantic": list(EMBEDDING),
        "route": ["route", *ROUTE],
        "state": ["residency", *STATE],
    }
    active = columns(kind, key.split("/")[0])
    # Permute task blocks within the development validation set. Route and state
    # are permuted jointly within tasks to preserve their observed association.
    all_pairs = validation.pivot(
        index="task_id", columns="route", values=target
    ).dropna()
    paired = validation[validation["task_id"].isin(all_pairs.index)].copy()
    if paired.empty:
        return {"coefficients": coefficients, "permutation_loss_increase": None}
    reference = loss(paired[target], prediction(model, paired, kind), kind)
    tasks = list(all_pairs.index)
    task_positions = {t: i for i, t in enumerate(tasks)}
    blocks = {}
    for family, names in groups.items():
        if any(n not in active for n in names):
            continue
        changes = []
        source = paired.set_index(["task_id", "route"], drop=False)
        for _ in range(30):
            shuffled = paired.copy()
            permutation = rng.permutation(tasks)
            swaps = rng.integers(2, size=len(tasks))
            if family in {"route", "state"}:
                other = {"qwen-fast": "qwen-strong", "qwen-strong": "qwen-fast"}
                keys = [
                    (t, other[r] if swaps[task_positions[t]] else r)
                    for t, r in zip(paired["task_id"], paired["route"], strict=True)
                ]
                # A route swap includes state to avoid contradictory load conditions.
                names = (
                    [*groups["route"], *groups["state"]]
                    if kind == "latency"
                    else groups["route"]
                )
            else:
                keys = [
                    (permutation[task_positions[t]], r)
                    for t, r in zip(paired["task_id"], paired["route"], strict=True)
                ]
            shuffled[names] = source.loc[keys, names].to_numpy()
            changes.append(
                loss(paired[target], prediction(model, shuffled, kind), kind)
                - reference
            )
        blocks[
            "route_and_state"
            if kind == "latency" and family in {"route", "state"}
            else family
        ] = {
            "mean": float(np.mean(changes)),
            "sd": float(np.std(changes)),
        }
        if kind == "latency" and family == "route":
            break
    return {
        "coefficients": coefficients,
        "permutation_loss_increase": blocks,
        "paired_tasks": len(tasks),
    }


def hardware() -> dict:
    try:
        cpu = (
            subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-CimInstance Win32_Processor).Name",
                ],
                capture_output=True,
                text=True,
                timeout=8,
                check=True,
            ).stdout.strip()
            if os.name == "nt"
            else platform.processor()
        )
    except (OSError, subprocess.SubprocessError):
        cpu = platform.processor()
    return {
        "cpu": cpu or None,
        "logical_cpus": os.cpu_count(),
        "platform": platform.platform(),
        "training_device": "CPU",
        "threads": 1,
    }


def train(output: Path) -> None:
    if output.exists():
        raise FileExistsError("Use a new output directory for each training run")
    manifest, tasks, panel = development()
    primary, timings, sources = matrices(manifest, tasks, panel)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as workspace:
        folder = Path(workspace) / "build"
        folder.mkdir()
        report, predictions, registries, all_cv, explain = {}, {}, {}, {}, {}
        with threadpool_limits(limits=1):
            for kind, dataset in zip(KINDS, (primary, timings), strict=True):
                data = dataset[dataset["split"] == "train"].reset_index(drop=True)
                validation = dataset[
                    (dataset["split"] == "validation")
                    & (dataset["source"] == "primary")
                ].reset_index(drop=True)
                diagnostic = dataset[
                    dataset["source"] == "phase2a_diagnostic"
                ].reset_index(drop=True)
                target = "correct" if kind == "correctness" else "wall_ms"
                start = perf_counter()
                models, cv, folds = fit_candidates(data, kind)
                train_seconds = perf_counter() - start
                raw = {
                    key: prediction(model, validation, kind)
                    for key, model in models.items()
                }
                strata = (
                    ("route", "category")
                    if kind == "correctness"
                    else ("route", "category", "residency")
                )
                metric = {
                    key: evaluation(validation, p, kind, strata)
                    for key, p in raw.items()
                }
                selected = select(metric, kind)
                all_cv[kind] = {"folds": folds, "candidates": cv}
                for key, model in models.items():
                    pipeline = (
                        model.named_steps["features"] if key != "baseline" else None
                    )
                    if pipeline is not None:
                        metric[key]["input_count"] = len(pipeline.feature_names_in_)
                        metric[key]["transformed_count"] = len(
                            pipeline.get_feature_names_out()
                        )
                        metric[key]["selected_parameters"] = next(
                            row["parameters"]
                            for row in cv
                            if row["candidate"] == key and row["selected_in_cv"]
                        )
                reference_metric = "log_loss" if kind == "correctness" else "mae_ms"
                report[kind] = {
                    "selected_fitted_model": selected,
                    "training_seconds": train_seconds,
                    "training_rows": len(data),
                    "training_groups": data["group"].nunique(),
                    "validation_rows": len(validation),
                    "validation_groups": validation["group"].nunique(),
                    "train_positive": int(data[target].sum())
                    if kind == "correctness"
                    else None,
                    "validation_candidates": metric,
                    "selected_beats_baseline_point_estimate": metric[selected]["all"][
                        reference_metric
                    ]
                    < metric["baseline"]["all"][reference_metric],
                    "uncertainty": uncertainty(
                        validation, raw[selected], raw["baseline"], kind
                    ),
                    "phase2a_residency_diagnostic": {
                        key: evaluation(
                            diagnostic,
                            prediction(model, diagnostic, kind),
                            kind,
                            ("route", "residency"),
                        )
                        for key, model in models.items()
                    }
                    if not diagnostic.empty
                    else None,
                }
                pred_columns = ["task_id", "route", "group", "category", target]
                pred_columns += (
                    ["evaluation"] if kind == "correctness" else ["residency"]
                )
                pred_frame = validation[pred_columns].copy()
                for key, values in raw.items():
                    pred_frame[key] = values
                predictions[kind] = pred_frame.to_dict(orient="records")
                explain[kind] = {
                    "selected": importance(
                        models[selected], selected, validation, kind
                    ),
                    "logistic_coefficients_by_variant": {
                        key: dict(
                            zip(
                                model.named_steps["features"].get_feature_names_out(),
                                model.named_steps["model"].coef_[0],
                                strict=True,
                            )
                        )
                        for key, model in models.items()
                        if key.endswith("/logistic")
                    },
                    "feature_family_ablation": {
                        family: min(
                            (
                                {"key": key, "loss": m["all"][reference_metric]}
                                for key, m in metric.items()
                                if key.startswith(family + "/")
                            ),
                            key=lambda entry: entry["loss"],
                            default=None,
                        )
                        for family in FAMILY_ORDER
                    },
                }
                name = f"{kind}.joblib"
                artifact = folder / name
                joblib.dump(models[selected], artifact, compress=3)
                reloaded = joblib.load(artifact)
                np.testing.assert_allclose(
                    prediction(reloaded, validation, kind),
                    raw[selected],
                    rtol=1e-10,
                    atol=1e-8,
                )
                registries[kind] = {
                    "filename": name,
                    "sha256": checksum(artifact),
                    "bytes": artifact.stat().st_size,
                    "selected": selected,
                    "parameters": metric[selected]["selected_parameters"],
                }

        pair_predictions = {
            f"{r['task_id']}/{r['route']}": {
                "probability": r[registries["correctness"]["selected"]],
                "predicted_ms": None,
            }
            for r in predictions["correctness"]
        }
        # Failed calls have no completed-latency target, but still get a prediction for simulation.
        latency_model = joblib.load(folder / "latency.joblib")
        simulation_rows = primary[primary["split"] == "validation"].copy()
        # Compare both candidates from the same hypothetical pre-request state.
        simulation_rows["residency"] = simulation_rows["route"].map(
            {
                "qwen-fast": "warm",
                "qwen-strong": "switch",
            }
        )
        for key, predicted in zip(
            (f"{r.task_id}/{r.route}" for r in simulation_rows.itertuples()),
            prediction(latency_model, simulation_rows, "latency"),
            strict=True,
        ):
            pair_predictions[key]["predicted_ms"] = float(predicted)

        symbolic = [
            row for row in panel.values() if row.config.id == "symbolic" and row.run
        ]
        symbolic_train = [row for row in symbolic if row.split == "train"]
        symbolic_support = {
            "eligible": len(symbolic),
            "correct": sum(row.correct is True for row in symbolic),
            "incorrect": sum(row.correct is False for row in symbolic),
            "execution_failed": sum(row.correct is None for row in symbolic),
            "ineligible": len(tasks) - len(symbolic),
            "training_eligible": len(symbolic_train),
            "training_correct": sum(row.correct is True for row in symbolic_train),
            "training_incorrect": sum(row.correct is False for row in symbolic_train),
            "policy": "deterministic bounded capability eligibility",
            "correctness_probability": None,
        }
        write_json(
            folder / "feature-schema.json",
            {
                "version": SCHEMA,
                "contract": FeatureInput.model_json_schema(),
                "lexical": LEXICAL,
                "embedding": EMBEDDING,
                "route": ["route", *ROUTE],
                "latency_only": ["residency", *STATE],
            },
        )
        write_json(
            folder / "training-manifest.json",
            {
                "artifact_version": ARTIFACT_VERSION,
                "feature_schema": SCHEMA,
                "dataset": VERSION,
                "dataset_manifest_sha256": manifest,
                "seed": SEED,
                "development_tasks": {
                    split: [t.id for t in tasks.values() if t.split == split]
                    for split in ("train", "validation")
                },
                "configurations": {
                    route: next(
                        o.config.model_dump(mode="json")
                        for o in panel.values()
                        if o.config.id == route
                    )
                    for route in CANDIDATES
                },
                "dependencies": {
                    name: version(name)
                    for name in (
                        "scikit-learn",
                        "numpy",
                        "scipy",
                        "pandas",
                        "joblib",
                        "threadpoolctl",
                        "pydantic",
                        "sympy",
                    )
                },
                "python": platform.python_version(),
                "hardware": hardware(),
                "evidence": sources,
                "training_seconds": {k: report[k]["training_seconds"] for k in KINDS},
                "selection_tolerance": TOLERANCE,
                "models": registries,
            },
        )
        for file, value in {
            "cross-validation.json": all_cv,
            "model-comparison.json": report,
            "validation-predictions.json": predictions,
            "feature-importance.json": explain,
            "correctness-audit.json": audit(tasks, panel),
            "feature-overhead.json": overhead(tasks),
            "offline-routing.json": simulation(tasks, panel, pair_predictions),
            "symbolic-policy.json": symbolic_support,
            "latency-components.json": sources["latency_components"],
            "model-cards.json": {
                key: {
                    "version": ARTIFACT_VERSION,
                    "selected_pipeline": registries[key],
                    "feature_schema": SCHEMA,
                    "training_rows": report[key]["training_rows"],
                    "validation_rows": report[key]["validation_rows"],
                    "validation_metrics": report[key]["validation_candidates"][
                        registries[key]["selected"]
                    ]["all"],
                    "primary_use": "offline frozen-development route comparison",
                    "target": "primary Qwen route success including execution failures"
                    if key == "correctness"
                    else "completed Qwen run wall time in milliseconds",
                    "limitations": [
                        "Frozen validation used for selection, six correlated families",
                        "Fixed Qwen model, prompt, configuration and workstation",
                        "No held-out evaluation",
                        "Uncalibrated probabilities"
                        if key == "correctness"
                        else "No failure-time or tail-latency prediction",
                    ],
                }
                for key in KINDS
            },
        }.items():
            write_json(folder / file, value)
        checksums = "".join(
            f"{checksum(path)}  {path.name}\n" for path in sorted(folder.iterdir())
        )
        (folder / "SHA256SUMS").write_text(checksums, encoding="ascii", newline="\n")
        folder.rename(output)
    print(f"Training artifacts written to {output}")


def load_local(kind: str, trusted_sha256: str) -> Any:
    """Load a fixed local generated artifact when an independently trusted hash is supplied."""
    if kind not in KINDS:
        raise ValueError("Unknown Phase 2B model")
    path = ARTIFACTS / f"{kind}.joblib"
    if path.resolve() != Path.cwd().resolve() / path:
        raise ValueError("Model path must be the canonical local artifact path")
    data = path.read_bytes()
    if sha256(data).hexdigest() != trusted_sha256:
        raise ValueError("Local model artifact checksum mismatch")
    import io

    return joblib.load(io.BytesIO(data))


def infer(model: Any, value: FeatureInput, kind: str) -> float:
    if kind not in KINDS:
        raise ValueError("Unknown Phase 2B model")
    features = extract(value)
    required = (
        name
        for block, _, names in model.named_steps["features"].transformers_
        if block != "remainder"
        for name in names
    )
    if any(name not in features for name in required):
        raise ValueError("This pipeline requires the matching MiniLM embedding")
    estimate = float(prediction(model, pd.DataFrame([features]), kind)[0])
    if (
        not np.isfinite(estimate)
        or estimate < 0
        or (kind == "correctness" and estimate > 1)
    ):
        raise ValueError("Invalid model estimate")
    return estimate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ARTIFACTS)
    train(parser.parse_args().output)


if __name__ == "__main__":
    main()
