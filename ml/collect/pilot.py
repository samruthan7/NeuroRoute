"""Collect or resume both Phase 1 fixed baselines against the running API."""

import argparse
import json
import re
import time
import unicodedata
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal
from uuid import UUID, uuid4

import httpx
import psycopg
from psycopg.rows import dict_row
from pydantic import Field, model_validator

from backend.app.config import Settings
from backend.app.execution.runs import digest
from backend.app.persistence.connection import connect_database
from backend.app.schemas import Contract, GenerationInput

ROUTES = ("qwen-fast", "qwen-strong")
BUDGET = {"deadline_seconds": 90, "max_output_tokens": 256}
ORIGIN = "http://127.0.0.1:8000"
TERMINAL = {"completed", "failed", "cancelled"}


class Task(Contract):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    group: str = Field(min_length=1)
    category: Literal["text_qa", "math", "document_qa"]
    input: str
    expected: str = Field(min_length=1)
    scorer: Literal["exact", "number", "citation", "human"]
    provenance: str = Field(min_length=1)


class Pilot(Contract):
    version: Literal["pilot-v1"]
    split: Literal["development"]
    rubric: Literal["pilot-rubric-v1"]
    tasks: list[Task] = Field(min_length=10, max_length=10)

    @model_validator(mode="after")
    def validate_manifest(self) -> "Pilot":
        if len({task.id for task in self.tasks}) != len(self.tasks):
            raise ValueError("Duplicate task identifiers")
        if {task.category for task in self.tasks} != {"text_qa", "math", "document_qa"}:
            raise ValueError("All three pilot categories are required")
        groups: dict[str, str] = {}
        for task in self.tasks:
            GenerationInput(text=task.input)
            if groups.setdefault(task.group, task.category) != task.category:
                raise ValueError("A task group must have a consistent category")
        return self


def normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split()).strip(
        " .!"
    )


def score(task: Task, run: dict[str, Any]) -> tuple[int | None, str]:
    if run["status"] != "completed":
        return 0, "execution_failed"
    if task.scorer == "human":
        return None, "human_review"
    answer = normalized(run["result"]["answer"])
    expected = normalized(task.expected)
    if task.scorer == "number":
        number = r"[+-]?\d+(?:\s*/\s*\d+|\.\d+)?"
        if re.fullmatch(number, answer):
            try:
                return int(
                    Fraction(answer.replace(" ", "")) == Fraction(expected)
                ), "scored"
            except (ValueError, ZeroDivisionError):
                pass
        return 0, "scored"
    if task.scorer == "citation":
        # The rubric specifies a single citation containing the supplied authoritative span.
        match = re.fullmatch(r"(.+?)\s*\[([a-z]\d+)\]", answer)
        reference = re.fullmatch(r"(.+?)\s*\[([a-z]\d+)\]", expected)
        assert reference is not None
        return int(match is not None and match.groups() == reference.groups()), "scored"
    return int(answer == expected), "scored"


def client_for(name: str = "pilot") -> httpx.Client:
    token = (Path(".runtime") / f"{name}.token").read_text(encoding="utf-8").strip()
    return httpx.Client(
        base_url=ORIGIN,
        headers={"Authorization": f"Bearer {token}"},
        timeout=12,
        trust_env=False,
    )


def checked(response: httpx.Response, status: int) -> dict[str, Any]:
    if response.status_code != status:
        raise RuntimeError(f"Unexpected HTTP status {response.status_code}")
    data: dict[str, Any] = response.json()
    return data


def replayable_request(
    client: httpx.Client,
    method: str,
    path: str,
    **kwargs: Any,
) -> httpx.Response:
    # Every submitted POST through this helper has a stable idempotency key.
    for attempt in range(3):
        try:
            response = client.request(method, path, **kwargs)
        except httpx.TransportError:
            if attempt == 2:
                raise
        else:
            if response.status_code not in {502, 503, 504} or attempt == 2:
                return response
        time.sleep(0.25 * (attempt + 1))
    raise AssertionError("Unreachable retry state")


def execute(
    client: httpx.Client,
    route: str,
    text: str,
    key: str,
    condition: str = "natural",
    *,
    component_input: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    accepted = checked(
        replayable_request(
            client,
            "POST",
            "/api/v1/runs",
            headers={"Idempotency-Key": key},
            json={
                "component": route,
                "input": (
                    component_input
                    if component_input is not None
                    else {"text": text, "condition": condition}
                ),
                "budget": BUDGET,
            },
        ),
        202,
    )
    path = f"/api/v1/runs/{accepted['run_id']}"
    deadline = time.monotonic() + 110
    while time.monotonic() < deadline:
        run = checked(replayable_request(client, "GET", path), 200)
        if run["status"] in TERMINAL:
            attempts: list[dict[str, Any]] = checked(
                replayable_request(client, "GET", path + "/telemetry"), 200
            )["attempts"]
            return run, attempts
        time.sleep(0.5)
    raise TimeoutError(
        "Run did not reach a terminal state before the collector deadline"
    )


def manifest() -> Pilot:
    return Pilot.model_validate_json(
        Path("benchmarks/datasets/pilot-v1.json").read_text(encoding="utf-8"),
    )


def configurations(client: httpx.Client) -> dict[str, dict[str, Any]]:
    entries = checked(client.get("/api/v1/components"), 200)["components"]
    configs = {entry["id"]: entry for entry in entries if entry["id"] in ROUTES}
    if set(configs) != set(ROUTES) or not all(
        item["model_digest"] for item in configs.values()
    ):
        raise RuntimeError("The two installed model digests could not be verified")
    return configs


def write_jsonl(
    path: Path, rows: list[dict[str, Any]], *, newline: str | None = None
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with scratch.open("x", encoding="utf-8", newline=newline) as file:
            for row in rows:
                file.write(json.dumps(row, default=str, ensure_ascii=False) + "\n")
        for attempt in range(4):
            try:
                scratch.replace(path)
                break
            except PermissionError:
                if attempt == 3:
                    raise
                time.sleep(0.10 * (attempt + 1))
    finally:
        scratch.unlink(missing_ok=True)


def owner_context(
    connection: psycopg.Connection[dict[str, Any]], owner: UUID | None = None
) -> UUID:
    if owner is None:
        token = Path(".runtime/pilot.token").read_text(encoding="utf-8").strip()
        row = connection.execute(
            "SELECT neuroroute.authenticate(%s) AS id",
            (sha256(token.encode()).hexdigest(),),
        ).fetchone()
        if not row or row["id"] is None:
            raise RuntimeError("Pilot authentication failed")
        owner = row["id"]
    assert owner is not None
    connection.execute(
        "SELECT set_config('neuroroute.owner_id', %s, true)", (str(owner),)
    )
    return owner


def create_batch(
    connection: psycopg.Connection[dict[str, Any]],
    owner: UUID,
    pilot: Pilot,
    config: str,
    manifest_hash: str,
) -> UUID:
    for task in pilot.tasks:
        key = (pilot.version, task.id)
        connection.execute(
            """
            INSERT INTO neuroroute.dataset_tasks
                (dataset_version,task_id,group_id,category,provenance,manifest_digest)
            VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (dataset_version,task_id) DO NOTHING
        """,
            (*key, task.group, task.category, task.provenance, manifest_hash),
        )
        row = connection.execute(
            """
            SELECT manifest_digest FROM neuroroute.dataset_tasks WHERE dataset_version=%s AND task_id=%s
        """,
            key,
        ).fetchone()
        if not row or row["manifest_digest"] != manifest_hash:
            raise RuntimeError(
                "The dataset version already maps to a different manifest"
            )
    connection.execute(
        """
        INSERT INTO neuroroute.benchmark_runs
            (id,owner_id,dataset_version,config_digest,rubric_version,regime)
        VALUES (%s,%s,%s,%s,%s,'natural') ON CONFLICT DO NOTHING
    """,
        (uuid4(), owner, pilot.version, config, pilot.rubric),
    )
    batch = connection.execute(
        """
        SELECT id FROM neuroroute.benchmark_runs
        WHERE owner_id=%s AND dataset_version=%s AND config_digest=%s AND regime='natural'
    """,
        (owner, pilot.version, config),
    ).fetchone()
    if not batch:
        raise RuntimeError("Pilot batch was not persisted")
    return batch["id"]


def collect(client: httpx.Client, output: Path) -> tuple[int, int]:
    pilot = manifest()
    configs = configurations(client)
    manifest_hash = digest(pilot.model_dump(mode="json"))
    config = digest(
        {
            "manifest": manifest_hash,
            "budget": BUDGET,
            "protocol": "fixed-paired-v2",
            "components": {
                route: (item["config_digest"], item["model_digest"])
                for route, item in configs.items()
            },
        }
    )
    settings = Settings()  # type: ignore[call-arg]
    with connect_database(
        settings.database_url,
        row_factory=dict_row,
        connect_timeout=5,
        autocommit=True,
        options="-c statement_timeout=5000",
    ) as connection:
        with connection.transaction():
            owner = owner_context(connection)
            batch = create_batch(connection, owner, pilot, config, manifest_hash)

        collected = resumed = 0
        for index, task in enumerate(pilot.tasks):
            order = ROUTES if index % 2 == 0 else ROUTES[::-1]
            for route in order:
                with connection.transaction():
                    owner_context(connection, owner)
                    found = connection.execute(
                        """
                        SELECT run_id FROM neuroroute.benchmark_results
                        WHERE benchmark_id=%s AND task_id=%s AND route=%s
                    """,
                        (batch, task.id, route),
                    ).fetchone()
                if found:
                    resumed += 1
                    continue
                run, attempts = execute(
                    client, route, task.input, digest([config, task.id, route])
                )
                if run["configuration_digest"] != configs[route][
                    "config_digest"
                ] or any(
                    attempt["telemetry"].get("model_digest")
                    not in {None, configs[route]["model_digest"]}
                    for attempt in attempts
                ):
                    raise RuntimeError(
                        "Baseline configuration changed during collection"
                    )
                value, status = score(task, run)
                with connection.transaction():
                    owner_context(connection, owner)
                    row = connection.execute(
                        """
                        INSERT INTO neuroroute.benchmark_results
                            (benchmark_id,owner_id,dataset_version,task_id,route,run_id,score,
                             evaluation_status)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING run_id
                    """,
                        (
                            batch,
                            owner,
                            pilot.version,
                            task.id,
                            route,
                            run["id"],
                            value,
                            status,
                        ),
                    ).fetchone()
                collected += int(row is not None)
                resumed += int(row is None)
                print(
                    f"{task.id} {route} {run['status']} {status} score={value}",
                    flush=True,
                )

        with connection.transaction():
            owner_context(connection, owner)
            rows = connection.execute(
                """
                SELECT b.dataset_version,b.config_digest,b.rubric_version,b.regime,
                       r.task_id,t.group_id,t.category,r.route,r.score,r.evaluation_status,
                       x.id AS run_id,x.status,x.result,x.error_code,x.run_wall_ms,
                       x.prompt_version,x.component_version,
                       COALESCE((SELECT jsonb_agg(jsonb_build_object(
                           'attempt_number',a.attempt_number,'status',a.status,
                           'error_code',a.error_code,'telemetry',a.telemetry
                       ) ORDER BY a.attempt_number) FROM neuroroute.node_attempts a
                       WHERE a.run_id=x.id AND a.owner_id=x.owner_id), '[]'::jsonb) AS attempts
                FROM neuroroute.benchmark_results r
                JOIN neuroroute.benchmark_runs b ON b.id=r.benchmark_id AND b.owner_id=r.owner_id
                JOIN neuroroute.dataset_tasks t
                    ON t.dataset_version=r.dataset_version AND t.task_id=r.task_id
                JOIN neuroroute.runs x ON x.id=r.run_id AND x.owner_id=r.owner_id
                WHERE r.benchmark_id=%s ORDER BY r.task_id,r.route
            """,
                (batch,),
            ).fetchall()
        write_jsonl(output, rows)
    return collected, resumed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/pilot/pilot-v1.jsonl")
    )
    args = parser.parse_args()
    try:
        with client_for() as client:
            collected, resumed = collect(client, args.output)
        print(f"Collected {collected}; resumed {resumed}.")
    except Exception as exc:  # noqa: BLE001 - keep driver credentials out of CLI failures
        message = (
            str(exc)
            if type(exc) in {RuntimeError, TimeoutError}
            else type(exc).__name__
        )
        parser.exit(1, f"Collection failed: {message}.\n")


if __name__ == "__main__":
    main()
