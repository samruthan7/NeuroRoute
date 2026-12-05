"""Read-only reconciliation of scoped Phase 2B run and held-out identities."""

import json
from collections import Counter
from uuid import UUID

from psycopg.rows import dict_row

from backend.app.config import Settings
from backend.app.execution.runs import digest
from backend.app.persistence.connection import connect_database
from backend.app.schemas import EmbeddingInput, GenerationInput, RunBudgetV1
from benchmarks.runner.phase2b import PROBES, ROOT
from ml.collect.phase2a import (
    CANDIDATES,
    FULL_OUTPUT,
    OUTPUT,
    RouteConfig,
    task_identity,
)
from ml.collect.pilot import BUDGET, owner_context
from ml.prepare.phase2a import DATA, SPLITS, VERSION, load_development, read_rows


def verify() -> dict:
    manifest, tasks = load_development(full=True)
    by_task = {t.id: t for t in tasks}
    held_ids = {row["id"] for row in read_rows(DATA / SPLITS) if row["split"] == "test"}
    records = [row for row in read_rows(FULL_OUTPUT) if row["run"]]
    records.extend(read_rows(PROBES))
    by_run = {UUID(record["run"]["id"]): record for record in records}
    if len(held_ids) != 30 or len(by_run) != len(records):
        raise ValueError("Unexpected split size or duplicate measured run")
    configs = {
        row["config"]["id"]: RouteConfig.model_validate(row["config"])
        for row in read_rows(OUTPUT)
    }
    # Idempotency identities depend on the task ID and fixed route metadata, not on labels.
    held_keys = [
        task_identity(manifest, task_id, configs[route])
        for task_id in sorted(held_ids)
        for route in CANDIDATES
    ]
    with (
        connect_database(
            Settings().database_url,
            row_factory=dict_row,
            connect_timeout=5,
            options="-c statement_timeout=12000",
        ) as connection,
        connection.transaction(),
    ):
        connection.execute("SET TRANSACTION READ ONLY")
        owner_context(connection)
        rows = connection.execute(
            """
            SELECT id,idempotency_key,request_fingerprint,component_id,component_version,
                   configuration_digest,prompt_version,status,result,error_code,run_wall_ms,
                   COALESCE((SELECT jsonb_agg(jsonb_build_object(
                       'attempt_number',a.attempt_number,'status',a.status,
                       'error_code',a.error_code,'telemetry',a.telemetry
                   ) ORDER BY a.attempt_number) FROM neuroroute.node_attempts a
                   WHERE a.run_id=x.id AND a.owner_id=x.owner_id), '[]'::jsonb) AS attempts
            FROM neuroroute.runs x WHERE x.id=ANY(%s)
            """,
            (list(by_run),),
        ).fetchall()
        counts: Counter[str] = Counter()
        for stored in rows:
            record = by_run[stored["id"]]
            snapshot = record["run"]
            for name in (
                "component_id",
                "component_version",
                "configuration_digest",
                "prompt_version",
                "status",
                "result",
                "error_code",
                "run_wall_ms",
            ):
                if stored[name] != snapshot[name]:
                    raise ValueError(f"Run snapshot differs for {name}")
            attempts = [
                {k: v for k, v in m.items() if k != "run_id"}
                for m in record["attempts"]
            ]
            if attempts != stored["attempts"]:
                raise ValueError("Stored attempt telemetry differs")
            component = snapshot["component_id"]
            if component == "minilm":
                value = EmbeddingInput(
                    texts=[by_task[key].prompt for key in record["task_ids"]]
                )
            else:
                task_id = (
                    record["task_id"] if "task_id" in record else record["task_ids"][0]
                )
                task = by_task[task_id]
                if component == "symbolic":
                    value = task.symbolic
                else:
                    value = GenerationInput(
                        text=task.prompt, condition=record.get("condition", "natural")
                    )
            if value is None:
                raise ValueError("Persisted symbolic run has no registered input")
            fingerprint = digest(
                {
                    "component": component,
                    "input": value.model_dump(mode="json"),
                    "budget": RunBudgetV1.model_validate(BUDGET).model_dump(
                        mode="json"
                    ),
                    "config": snapshot["configuration_digest"],
                }
            )
            if (
                fingerprint != stored["request_fingerprint"]
                or record["key"] != stored["idempotency_key"]
            ):
                raise ValueError(
                    "Stored request fingerprint or execution identity differs"
                )
            counts[component] += 1
        reserved = connection.execute(
            "SELECT COUNT(*) AS n FROM neuroroute.runs WHERE idempotency_key=ANY(%s)",
            (held_keys,),
        ).fetchone()
        benchmark = connection.execute(
            "SELECT COUNT(*) AS n FROM neuroroute.benchmark_results WHERE dataset_version=%s AND task_id=ANY(%s)",
            (VERSION, sorted(held_ids)),
        ).fetchone()
    if (
        len(rows) != len(records)
        or not reserved
        or not benchmark
        or reserved["n"]
        or benchmark["n"]
    ):
        raise ValueError("Missing persisted run or held-out route outcomes detected")
    return {
        "protocol": "phase2b-persistence-v1",
        "dataset_manifest_sha256": manifest,
        "owner_scoped_verified_runs": len(rows),
        "verified_components": dict(counts),
        "held_out_task_ids_checked": len(held_ids),
        "held_out_reserved_keys_checked": len(held_keys),
        "held_out_reserved_runs": reserved["n"],
        "held_out_benchmark_results": benchmark["n"],
    }


if __name__ == "__main__":
    try:
        result = verify()
    except Exception as error:  # noqa: BLE001 - keep DB diagnostics private
        raise SystemExit(
            f"Persistence verification stopped ({type(error).__name__})"
        ) from None
    destination = ROOT / "persistence-v1.json"
    destination.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps(result, sort_keys=True))
