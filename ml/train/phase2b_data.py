"""Build feature matrices and disjoint targets from frozen development evidence."""

from collections import Counter
from statistics import median
from typing import Any

import pandas as pd

from backend.app.execution.runs import digest
from backend.app.schemas import AttemptSnapshotV1, RunSnapshotV1
from benchmarks.runner.phase2a_residency import PATH as RESIDENCY_2A
from benchmarks.runner.phase2b import PROBES, embeddings
from ml.collect.phase2a import (
    CANDIDATES,
    FULL_OUTPUT,
    OUTPUT,
    Outcome,
    RouteConfig,
    checkpoint,
)
from ml.collect.pilot import BUDGET, ROUTES
from ml.prepare.phase2a import Task, checksum, load_development, read_rows
from ml.train.phase2b_features import FeatureInput, Route, extract, symbolic_eligible


def development() -> tuple[str, dict[str, Task], dict[str, Outcome]]:
    manifest, tasks = load_development(full=True)
    _, pilot = load_development()
    original_rows = read_rows(OUTPUT)
    configs = {
        row["config"]["id"]: RouteConfig.model_validate(row["config"])
        for row in original_rows
    }
    if set(configs) != set(CANDIDATES):
        raise ValueError("Incomplete Phase 2A configurations")
    original = checkpoint(OUTPUT, manifest, pilot, configs)
    panel = checkpoint(FULL_OUTPUT, manifest, tasks, configs)
    if (
        len(original) != 150
        or len(panel) != 360
        or any(panel.get(job) != row for job, row in original.items())
    ):
        raise ValueError("Incomplete development panel or altered Phase 2A evidence")
    for route in ROUTES:
        config = configs[route]
        if config.config_digest != digest(
            {
                "component": route,
                "version": config.version,
                "model": config.model,
                "options": {
                    "num_ctx": 2048,
                    "num_predict": 256,
                    "temperature": 0.0,
                    "seed": 42,
                },
                "prompt": config.prompt_version,
            }
        ):
            raise ValueError("Unrecognized primary generation options")
    for task in tasks:
        row = panel[f"{task.id}/symbolic"]
        if (row.eligibility == "eligible") != symbolic_eligible(task.symbolic):
            raise ValueError("Symbolic manifest and bounded grammar disagree")
    return manifest, {t.id: t for t in tasks}, panel


def feature_row(
    task: Task,
    route: Route,
    attempts: list[AttemptSnapshotV1],
    vector: list[float] | None = None,
) -> dict:
    # The adapter records resident_before immediately before provider dispatch.
    # Queue duration and all other attempt measurements are excluded.
    resident = attempts[0].telemetry.resident_before if attempts else None
    value = FeatureInput.model_validate(
        {
            "text": task.prompt,
            "route": route,
            "budget": BUDGET,
            "resident_models": resident,
            "embedding": vector,
        }
    )
    return extract(value)


def matrices(
    manifest: str,
    tasks: dict[str, Task],
    panel: dict[str, Outcome],
    *,
    lexical_only: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    vectors = {} if lexical_only else embeddings(manifest, set(tasks))
    primary, latency = [], []
    counts: Counter[str] = Counter()
    component_samples: dict[str, list[dict[str, float | None]]] = {}

    def add_components(
        source: str,
        route: str,
        state: str,
        o_wall: float,
        attempts: list[AttemptSnapshotV1],
    ) -> None:
        if len(attempts) != 1:
            return
        t = attempts[0].telemetry
        component_samples.setdefault(f"{source}/{route}/{state}", []).append(
            {
                "run_wall_ms": o_wall,
                "queue_ms": t.queue_ms,
                "provider_load_ms": t.load_ns / 1e6 if t.load_ns is not None else None,
                "provider_prefill_ms": t.prefill_ns / 1e6
                if t.prefill_ns is not None
                else None,
                "provider_generation_ms": t.generation_ns / 1e6
                if t.generation_ns is not None
                else None,
                "wall_less_provider_ms": o_wall - t.ollama_total_ns / 1e6
                if t.ollama_total_ns is not None
                else None,
                "output_tokens": t.output_tokens,
            }
        )

    def timing(attempts: list[AttemptSnapshotV1]) -> dict:
        if not lexical_only or len(attempts) != 1:
            return {}
        t = attempts[0].telemetry
        return {
            "load_ms": t.load_ns / 1e6 if t.load_ns is not None else None,
            "queue_ms": t.queue_ms,
            "resident_before": t.resident_before,
        }

    for task in tasks.values():
        for route in ROUTES:
            row = panel[f"{task.id}/{route}"]
            assert row.run is not None
            data = {
                **feature_row(
                    task,
                    row.config.id,
                    row.attempts,
                    None if lexical_only else vectors[task.id],
                ),  # type: ignore[arg-type]
                "task_id": task.id,
                "split": task.split,
                "group": task.group,
                "category": task.category,
                "correct": int(row.correct is True),
                "evaluation": row.evaluation,
                "source": "primary",
            }
            primary.append(data)
            if row.run.status == "completed" and row.run.run_wall_ms is not None:
                add_components(
                    task.split + "-primary",
                    route,
                    str(data["residency"]),
                    row.run.run_wall_ms,
                    row.attempts,
                )
                latency.append(
                    {**data, **timing(row.attempts), "wall_ms": row.run.run_wall_ms}
                )

    seen = {o.run.id for o in panel.values() if o.run is not None}
    controlled = [
        (row, [row["task_id"]], row["intended"], "phase2a")
        for row in read_rows(RESIDENCY_2A)
    ] + [
        (row, row["task_ids"], row["name"].removeprefix("residency-"), "phase2b")
        for row in read_rows(PROBES)
        if row["name"].startswith("residency-")
    ]
    for raw, ids, condition, source in controlled:
        if condition == "setup":
            continue
        task = tasks[ids[0]]
        if (source == "phase2b" and task.split != "train") or raw[
            "manifest_sha256"
        ] != manifest:
            raise ValueError("Controlled telemetry must match frozen training tasks")
        run = RunSnapshotV1.model_validate(raw["run"])
        route = run.component_id
        if run.id in seen or route not in ROUTES:
            raise ValueError("Invalid controlled run identity")
        seen.add(run.id)
        config = panel[f"{task.id}/{route}"].config
        attempts = [AttemptSnapshotV1.model_validate(a) for a in raw["attempts"]]
        if (
            run.configuration_digest != config.config_digest
            or any(
                a.run_id != run.id
                or a.telemetry.model_digest not in {None, config.model_digest}
                for a in attempts
            )
            or (
                run.status == "completed"
                and (
                    not attempts
                    or attempts[-1].telemetry.model_digest != config.model_digest
                )
            )
        ):
            raise ValueError("Controlled telemetry configuration mismatch")
        if run.status != "completed" or run.run_wall_ms is None:
            counts[f"{source}/failed"] += 1
            continue
        features = feature_row(task, config.id, attempts)  # type: ignore[arg-type]
        counts[f"{source}/{route}/{condition}/{features['residency']}"] += 1
        if source == "phase2a":
            # Its one task is in validation. Reserve it for a separate residency diagnostic.
            feature_source = "phase2a_diagnostic"
        else:
            feature_source = source
        add_components(
            feature_source, route, str(features["residency"]), run.run_wall_ms, attempts
        )
        latency.append(
            {
                **features,
                **timing(attempts),
                "task_id": task.id,
                "split": task.split,
                "group": task.group,
                "category": task.category,
                "source": feature_source,
                "wall_ms": run.run_wall_ms,
            }
        )
    return (
        pd.DataFrame(primary),
        pd.DataFrame(latency),
        {
            "controlled_counts": dict(counts),
            "miniLM_configuration": next(
                r["config"] for r in read_rows(PROBES) if r["name"] == "embedding-batch"
            ),
            "latency_components": {
                regime: {
                    metric: {
                        "observations": len(values),
                        "median": median(values) if values else None,
                    }
                    for metric in samples[0]
                    for values in [
                        [r[metric] for r in samples if r[metric] is not None]
                    ]
                }
                for regime, samples in component_samples.items()
            },
            "evidence_sha256": {
                str(p): checksum(p) for p in (OUTPUT, FULL_OUTPUT, RESIDENCY_2A, PROBES)
            },
        },
    )
