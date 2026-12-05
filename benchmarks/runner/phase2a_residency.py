"""Repeated, separately checkpointed residency probes on one approved development task."""

import argparse
from pathlib import Path

import httpx

from backend.app.execution.guard import ProcessGuard
from backend.app.execution.runs import digest
from backend.app.schemas import AttemptSnapshotV1, RunSnapshotV1
from ml.collect.phase2a import route_configs
from ml.collect.pilot import BUDGET, ROUTES, client_for, execute, write_jsonl
from ml.prepare.phase2a import load_development, read_rows

PATH = Path("artifacts/phase2a/residency-v1.jsonl")
FAST, STRONG = ROUTES
PROTOCOL = "phase2a-residency-v1"
SEQUENCE = (
    ("setup", FAST, "natural"),
    ("cold", FAST, "request_unload"),
    ("warm", FAST, "natural"),
    ("fast_to_strong", STRONG, "natural"),
    ("cold", STRONG, "request_unload"),
    ("warm", STRONG, "natural"),
    ("strong_to_fast", FAST, "natural"),
)
REPEATS = 2


def observed(attempts: list[AttemptSnapshotV1]) -> str:
    if not attempts:
        return "unavailable"
    final = attempts[-1]
    timing = final.telemetry
    before, after, target = timing.resident_before, timing.resident_after, timing.model
    if (
        final.status != "completed"
        or before is None
        or after is None
        or target not in after
    ):
        return "unavailable"
    if target in before:
        return "warm"
    if not before:
        return "cold"
    if before == ["qwen2.5:1.5b"] and target == "qwen2.5:7b":
        return "fast_to_strong"
    if before == ["qwen2.5:7b"] and target == "qwen2.5:1.5b":
        return "strong_to_fast"
    return "other_target_load"


def collect(client: httpx.Client, path: Path) -> tuple[int, int]:
    with ProcessGuard(Path(".runtime/phase2a-collector")):
        manifest, tasks = load_development()
        task = min((task for task in tasks if task.symbolic), key=lambda task: task.id)
        configs = route_configs(client)
        rows = read_rows(path) if path.exists() else []
        resumed = len(rows)
        ids = set()
        steps = SEQUENCE * REPEATS
        if len(rows) > len(steps):
            raise ValueError("Unexpected residency checkpoint length")
        for index, (regime, route, condition) in enumerate(steps):
            repeat = index // len(SEQUENCE) + 1
            config = configs[route]
            identity = {
                "protocol": PROTOCOL,
                "manifest_sha256": manifest,
                "task_id": task.id,
                "repeat": repeat,
                "index": index,
                "intended": regime,
                "condition": condition,
                "config": config.model_dump(mode="json"),
            }
            key = digest([identity, BUDGET])
            if index < resumed:
                row = rows[index]
                if row["key"] != key or any(
                    row[name] != value for name, value in identity.items()
                ):
                    raise ValueError("Residency checkpoint identity mismatch")
                raw, attempts = row["run"], row["attempts"]
            else:
                raw, attempts = execute(client, route, task.prompt, key, condition)
            run = RunSnapshotV1.model_validate(raw)
            telemetry = [AttemptSnapshotV1.model_validate(a) for a in attempts]
            actual = observed(telemetry)
            if (
                run.id in ids
                or run.component_id != route
                or run.configuration_digest != config.config_digest
                or run.component_version != config.version
                or run.prompt_version != config.prompt_version
                or any(
                    a.run_id != run.id
                    or a.telemetry.model_digest not in {None, config.model_digest}
                    for a in telemetry
                )
                or (index < resumed and rows[index]["observed"] != actual)
            ):
                raise ValueError("Invalid residency checkpoint run or measurement")
            ids.add(run.id)
            if index >= resumed:
                row = {
                    **identity,
                    "key": key,
                    "run": raw,
                    "attempts": attempts,
                    "observed": actual,
                }
                rows.append(row)
                write_jsonl(path, rows)
                print(
                    f"Repeat {repeat}, {route}: {regime} planned, {actual} observed.",
                    flush=True,
                )
        return len(rows) - resumed, resumed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=PATH)
    args = parser.parse_args()
    try:
        with client_for() as client:
            added, resumed = collect(client, args.output)
        print(f"New residency probes: {added}. Resumed: {resumed}.")
    except Exception as exc:  # noqa: BLE001 - sanitize provider failures
        parser.exit(
            1,
            f"Residency collection stopped ({type(exc).__name__}). Resume with the same output path.\n",
        )


if __name__ == "__main__":
    main()
