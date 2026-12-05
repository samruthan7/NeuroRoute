"""Serial, resumable collection for the authorized 50-task development gate."""

import argparse
import math
from pathlib import Path
from time import perf_counter
from typing import Annotated, Any, Final, Literal, Self

import httpx
from pydantic import Field, StrictBool, model_validator

from backend.app.adapters.ollama import PROMPT_VERSION
from backend.app.execution.guard import ProcessGuard
from backend.app.execution.runs import digest
from backend.app.schemas import (
    AttemptSnapshotV1,
    Contract,
    GenerationOutput,
    RunSnapshotV1,
    SymbolicOutput,
)
from ml.collect.pilot import (
    BUDGET,
    ROUTES,
    TERMINAL,
    checked,
    client_for,
    execute,
    normalized,
    write_jsonl,
)
from ml.prepare.phase2a import (
    RUBRIC,
    VERSION,
    Task,
    citation,
    load_development,
    number,
    read_rows,
)

OUTPUT = Path("artifacts/phase2a/neuroroute-150-v1-outcomes.jsonl")
FULL_OUTPUT = Path("artifacts/phase2b/development-outcomes-v1.jsonl")
PROTOCOL: Final = "model-grouped-development-v1"
CANDIDATES = (*ROUTES, "symbolic")
Route = Literal["qwen-fast", "qwen-strong", "symbolic"]


class RouteConfig(Contract):
    id: Route
    version: str
    model: str | None
    model_digest: str | None
    config_digest: str
    prompt_version: str | None


class Outcome(Contract):
    dataset: Literal["neuroroute-150-v1"] = VERSION
    rubric: Literal["phase2a-rubric-v1"] = RUBRIC
    protocol: Literal["model-grouped-development-v1"] = PROTOCOL
    manifest_sha256: str
    config: RouteConfig
    key: str
    task_id: str
    group: str
    split: Literal["train", "validation"]
    category: str
    eligibility: Literal["eligible", "no_registered_symbolic_input"]
    evaluation: Literal["correct", "incorrect", "execution_failed", "ineligible"]
    correct: StrictBool | None
    run: RunSnapshotV1 | None = None
    attempts: list[AttemptSnapshotV1] = Field(default_factory=list)
    collector_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None = None

    @model_validator(mode="after")
    def validate_execution(self) -> Self:
        if self.eligibility != "eligible":
            if (
                self.config.id != "symbolic"
                or self.evaluation != "ineligible"
                or self.correct is not None
                or self.run is not None
                or self.attempts
                or self.collector_seconds is not None
            ):
                raise ValueError("Invalid ineligible outcome")
            return self
        run = self.run
        config = self.config
        if (
            run is None
            or run.status not in TERMINAL
            or run.component_id != config.id
            or run.configuration_digest != config.config_digest
            or run.component_version != config.version
            or run.prompt_version != config.prompt_version
            or run.finished_at is None
            or run.finished_at < run.created_at
            or self.collector_seconds is None
        ):
            raise ValueError("Missing terminal run or configuration mismatch")
        if run.run_wall_ms is not None and (
            not math.isfinite(run.run_wall_ms) or run.run_wall_ms < 0
        ):
            raise ValueError("Invalid run timing")
        if run.status == "completed":
            expected_output = (
                SymbolicOutput if config.id == "symbolic" else GenerationOutput
            )
            if (
                not self.attempts
                or self.attempts[-1].status != "completed"
                or not isinstance(run.result, expected_output)
                or run.run_wall_ms is None
                or type(self.correct) is not bool
                or self.evaluation != ("correct" if self.correct else "incorrect")
            ):
                raise ValueError("Completed run is missing output, label or telemetry")
        elif self.correct is not None or self.evaluation != "execution_failed":
            raise ValueError("An execution failure has no correctness label")
        for index, attempt in enumerate(self.attempts, 1):
            timing = attempt.telemetry
            measurements = (
                timing.wall_ms,
                timing.queue_ms,
                timing.ollama_total_ns,
                timing.load_ns,
                timing.prefill_ns,
                timing.generation_ns,
                timing.input_tokens,
                timing.output_tokens,
                timing.generation_tokens_per_second,
                timing.timeout_count,
                timing.retry_count,
            )
            if (
                attempt.run_id != run.id
                or attempt.attempt_number != index
                or timing.finished_at < timing.started_at
                or any(
                    n is not None and (not math.isfinite(n) or n < 0)
                    for n in measurements
                )
                or timing.model_digest not in {None, config.model_digest}
                or timing.model not in {None, config.model}
                or (
                    config.id in ROUTES
                    and attempt.status == "completed"
                    and (timing.model_digest is None or timing.model is None)
                )
            ):
                raise ValueError("Invalid attempt telemetry")
        return self


def score(task: Task, run: RunSnapshotV1) -> bool | None:
    if run.status != "completed":
        return None
    result = run.result
    if isinstance(result, SymbolicOutput):
        answer = result.result
        if isinstance(answer, list):
            if len(answer) != 1:
                return False
            answer = answer[0]
    elif isinstance(result, GenerationOutput):
        answer = result.answer
    else:
        raise TypeError("Unexpected result type")
    if task.scorer == "number":
        return number(answer) == number(task.expected)
    if task.scorer == "citation":
        return citation(answer) == citation(task.expected)
    if task.category == "instruction_following":
        return answer.strip() == task.expected
    return normalized(answer) == normalized(task.expected)


def route_configs(client: httpx.Client) -> dict[str, RouteConfig]:
    entries = checked(client.get("/api/v1/components"), 200)["components"]
    configs = {
        item["id"]: RouteConfig(
            id=item["id"],
            version=item["version"],
            model=item["model"],
            model_digest=item["model_digest"],
            config_digest=item["config_digest"],
            prompt_version=PROMPT_VERSION if item["id"] in ROUTES else None,
        )
        for item in entries
        if item["id"] in CANDIDATES
    }
    expected = {"qwen-fast": "qwen2.5:1.5b", "qwen-strong": "qwen2.5:7b"}
    if set(configs) != set(CANDIDATES) or any(
        configs[route].model != model or not configs[route].model_digest
        for route, model in expected.items()
    ):
        raise ValueError("Required registered route or model identity changed")
    return configs


def identity(manifest: str, task: Task, config: RouteConfig) -> str:
    return task_identity(manifest, task.id, config)


def task_identity(manifest: str, task_id: str, config: RouteConfig) -> str:
    return digest(
        [VERSION, RUBRIC, PROTOCOL, manifest, task_id, config.model_dump(), BUDGET]
    )


def expected_jobs(
    tasks: list[Task], configs: dict[str, RouteConfig]
) -> dict[str, tuple[Task, RouteConfig]]:
    return {
        (task.id + "/" + route): (task, configs[route])
        for route in CANDIDATES
        for task in tasks
    }


def checkpoint(
    path: Path,
    manifest: str,
    tasks: list[Task],
    configs: dict[str, RouteConfig],
) -> dict[str, Outcome]:
    jobs = expected_jobs(tasks, configs)
    rows: dict[str, Outcome] = {}
    runs = set()
    if not path.exists():
        return rows
    for raw in read_rows(path):
        row = Outcome.model_validate(raw)
        job = f"{row.task_id}/{row.config.id}"
        if job not in jobs or job in rows:
            raise ValueError("Unexpected or duplicate checkpoint job")
        task, config = jobs[job]
        if (
            row.manifest_sha256 != manifest
            or row.key != identity(manifest, task, config)
            or row.config != config
            or row.group != task.group
            or row.split != task.split
            or row.category != task.category
            or (row.eligibility == "eligible")
            != (config.id != "symbolic" or task.symbolic is not None)
        ):
            raise ValueError("Checkpoint identity, metadata or eligibility changed")
        if row.run is not None:
            if row.run.id in runs or row.correct != score(task, row.run):
                raise ValueError("Duplicate run or invalid score")
            runs.add(row.run.id)
        rows[job] = row
    return rows


def run_job(
    client: httpx.Client, manifest: str, task: Task, config: RouteConfig
) -> Outcome:
    metadata: dict[str, Any] = {
        "manifest_sha256": manifest,
        "config": config,
        "task_id": task.id,
        "key": identity(manifest, task, config),
        "group": task.group,
        "split": task.split,
        "category": task.category,
    }
    if config.id == "symbolic" and task.symbolic is None:
        return Outcome(
            **metadata,
            eligibility="no_registered_symbolic_input",
            evaluation="ineligible",
            correct=None,
        )
    start = perf_counter()
    raw, attempts = execute(
        client,
        config.id,
        task.prompt,
        metadata["key"],
        component_input=task.symbolic.model_dump()
        if config.id == "symbolic" and task.symbolic
        else None,
    )
    run = RunSnapshotV1.model_validate(raw)
    result = score(task, run)
    evaluation = (
        "execution_failed" if result is None else ("correct" if result else "incorrect")
    )
    return Outcome(
        **metadata,
        eligibility="eligible",
        evaluation=evaluation,
        correct=result,
        run=run,
        attempts=[AttemptSnapshotV1.model_validate(a) for a in attempts],
        collector_seconds=perf_counter() - start,
    )


def collect(client: httpx.Client, path: Path, *, full: bool = False) -> tuple[int, int]:
    with ProcessGuard(Path(".runtime/phase2a-collector")):
        if full and path.resolve() == OUTPUT.resolve():
            raise ValueError("Phase 2B requires a separate checkpoint")
        manifest, tasks = load_development(full=True) if full else load_development()
        configs = route_configs(client)
        rows = checkpoint(path, manifest, tasks, configs)
        if full:
            _, pilot = load_development()
            original = checkpoint(OUTPUT, manifest, pilot, configs)
            if len(original) != len(pilot) * len(CANDIDATES):
                raise ValueError("Incomplete Phase 2A checkpoint")
            if not rows:
                write_jsonl(
                    path, [row.model_dump(mode="json") for row in original.values()]
                )
                rows = original.copy()
            if any(rows.get(key) != value for key, value in original.items()):
                raise ValueError("Phase 2A checkpoint rows changed")
        resumed = len(rows)
        for job, (task, config) in expected_jobs(tasks, configs).items():
            if job not in rows:
                row = run_job(client, manifest, task, config)
                rows[job] = row
                write_jsonl(
                    path, [saved.model_dump(mode="json") for saved in rows.values()]
                )
                if row.run:
                    print(f"{job}: {row.evaluation}", flush=True)
        checkpoint(path, manifest, tasks, configs)
        return len(rows) - resumed, resumed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--full-development", action="store_true")
    args = parser.parse_args()
    try:
        with client_for() as client:
            start = perf_counter()
            path = args.output or (FULL_OUTPUT if args.full_development else OUTPUT)
            added, resumed = collect(client, path, full=args.full_development)
            print(
                f"New rows: {added}. Resumed: {resumed}. Invocation seconds: {perf_counter() - start:.3f}."
            )
    except Exception as exc:  # noqa: BLE001 - provider errors may contain private endpoint details
        parser.exit(
            1,
            f"Collection stopped ({type(exc).__name__}). Resume with the same output path.\n",
        )


if __name__ == "__main__":
    main()
