"""Serial MiniLM and training-only residency measurement via the registered API."""

from pathlib import Path
from time import perf_counter
from typing import Any

import httpx

from backend.app.execution.guard import ProcessGuard
from backend.app.execution.runs import digest
from backend.app.schemas import EmbeddingOutput, RunSnapshotV1, TelemetryV1
from benchmarks.runner.phase2a_residency import SEQUENCE
from ml.collect.phase2a import route_configs
from ml.collect.pilot import BUDGET, ROUTES, checked, client_for, execute, write_jsonl
from ml.prepare.phase2a import Task, load_development, read_rows

ROOT = Path("artifacts/phase2b")
PROBES = ROOT / "feature-probes-v1.jsonl"


def collect(client: httpx.Client) -> None:
    manifest, tasks = load_development(full=True)
    configs = route_configs(client)
    component = next(
        item
        for item in checked(client.get("/api/v1/components"), 200)["components"]
        if item["id"] == "minilm"
    )
    if component["model"] != "all-minilm:l6-v2" or not component["model_digest"]:
        raise ValueError("Unexpected embedding model identity")
    train = [t for t in tasks if t.split == "train"]
    short = min(train, key=lambda t: (len(t.prompt), t.id))
    long = max(train, key=lambda t: (len(t.prompt), t.id))
    rows = read_rows(PROBES) if PROBES.exists() else []
    position = 0

    def measure(
        name: str,
        route: str,
        selected: list[Task],
        condition: str = "natural",
        repeat: int = 0,
    ) -> None:
        nonlocal position
        config = (
            component if route == "minilm" else configs[route].model_dump(mode="json")
        )
        ids = [t.id for t in selected]
        key = digest(
            [
                "phase2b-probes-v1",
                manifest,
                name,
                route,
                ids,
                condition,
                repeat,
                config,
                BUDGET,
            ]
        )
        metadata = {
            "key": key,
            "name": name,
            "route": route,
            "task_ids": ids,
            "repeat": repeat,
            "condition": condition,
            "config": config,
            "manifest_sha256": manifest,
        }
        if position < len(rows):
            row = rows[position]
            if any(row[k] != v for k, v in metadata.items()):
                raise ValueError("Probe checkpoint identity changed")
        else:
            start = perf_counter()
            run, attempts = execute(
                client,
                route,
                selected[0].prompt,
                key,
                condition,
                component_input={"texts": [t.prompt for t in selected]}
                if route == "minilm"
                else None,
            )
            row = dict(
                **metadata,
                run=run,
                attempts=attempts,
                collector_ms=(perf_counter() - start) * 1000,
            )
        snapshot = RunSnapshotV1.model_validate(row["run"])
        telemetry = TelemetryV1.model_validate(
            {"run_id": snapshot.id, "attempts": row["attempts"]}
        )
        if (
            snapshot.component_id != route
            or snapshot.configuration_digest != config["config_digest"]
            or any(
                t.run_id != snapshot.id
                or t.telemetry.model_digest not in {None, config["model_digest"]}
                for t in telemetry.attempts
            )
        ):
            raise ValueError("Probe telemetry provenance mismatch")
        if position == len(rows):
            rows.append(row)
            write_jsonl(PROBES, rows)
            print(f"{name}/{route}/{repeat}: {snapshot.status}", flush=True)
        position += 1

    # Additional controlled training-only probes at the input-length extremes.
    for repeat, task in enumerate((short, long), 1):
        for name, route, condition in SEQUENCE:
            measure("residency-" + name, route, [task], condition, repeat)

    # Pair identical warm baseline and post-embedding LLM prompts.
    for route in ROUTES:
        for repeat, task in enumerate((short, long), 1):
            measure("embedding-setup", route, [task], repeat=repeat)
            measure("embedding-baseline", route, [task], repeat=repeat)
            measure(
                "embedding-single",
                "minilm",
                [task],
                repeat=repeat + 2 * ROUTES.index(route),
            )
            measure("embedding-after", route, [task], repeat=repeat)

    for offset in range(0, len(tasks), 8):
        measure("embedding-batch", "minilm", tasks[offset : offset + 8])

    if position != len(rows):
        raise ValueError("Unexpected extra probe records")


def embeddings(manifest: str, task_ids: set[str]) -> dict[str, list[float]]:
    vectors: dict[str, list[float]] = {}
    model_identity = None
    for row in read_rows(PROBES):
        if row["name"] != "embedding-batch":
            continue
        run = RunSnapshotV1.model_validate(row["run"])
        config: dict[str, Any] = row["config"]
        identity = (config["model"], config["model_digest"], config["config_digest"])
        if model_identity is not None and identity != model_identity:
            raise ValueError("Mixed embedding configurations")
        model_identity = identity
        if (
            row["manifest_sha256"] != manifest
            or run.component_id != "minilm"
            or run.status != "completed"
            or not isinstance(run.result, EmbeddingOutput)
            or run.configuration_digest != config["config_digest"]
        ):
            raise ValueError("Missing or incompatible MiniLM observation")
        for task_id, vector in zip(row["task_ids"], run.result.vectors, strict=True):
            if task_id not in task_ids or task_id in vectors:
                raise ValueError("Unexpected or duplicate embedding task")
            vectors[task_id] = vector
    if set(vectors) != task_ids:
        raise ValueError("Incomplete development embeddings")
    return vectors


if __name__ == "__main__":
    try:
        with ProcessGuard(Path(".runtime/phase2a-collector")), client_for() as client:
            collect(client)
    except Exception as error:  # noqa: BLE001 - keep provider diagnostics private
        raise SystemExit(
            f"Probe collection stopped ({type(error).__name__}). Resume with the same checkpoint."
        ) from None
