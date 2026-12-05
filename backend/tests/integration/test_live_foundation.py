import os
import time
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from psycopg.errors import InsufficientPrivilege
from psycopg.rows import dict_row

from backend.app.config import Settings
from backend.app.persistence.connection import connect_database
from ml.collect.pilot import ORIGIN, checked, client_for, collect

pytestmark = pytest.mark.skipif(
    os.environ.get("NEUROROUTE_LIVE_TESTS") != "1",
    reason="Live verification needs the running API, local credentials, Ollama and Supabase",
)


def test_live_health_readiness_auth_and_body_limits() -> None:
    with httpx.Client(base_url=ORIGIN, trust_env=False) as client:
        live = client.get("/healthz")
        assert live.status_code == 200
        assert live.headers["x-request-id"]
        ready = client.get("/readyz")
        assert ready.status_code == 200
        assert ready.json() == {
            "status": "ready",
            "database": True,
            "ollama_models": True,
            "dispatcher": True,
        }
        for headers in ({}, {"Authorization": "Bearer " + "a" * 43}):
            assert client.get("/api/v1/components", headers=headers).status_code == 401
        assert client.post("/api/v1/runs", content=b"x" * 17000).status_code == 413
    with client_for("isolation-a") as client:
        assert len(checked(client.get("/api/v1/components"), 200)["components"]) == 4
        response = client.post(
            "/api/v1/runs",
            json={"component": "symbolic", "input": {"private": "example"}},
            headers={"Idempotency-Key": uuid4().hex},
        )
        assert response.status_code == 422
        assert "example" not in response.text


def submit(client: httpx.Client, component: str, value: dict) -> tuple[str, dict, list]:
    key = uuid4().hex
    body = {"component": component, "input": value}
    headers = {"Idempotency-Key": key}
    accepted = checked(client.post("/api/v1/runs", json=body, headers=headers), 202)
    run_id = accepted["run_id"]
    path = f"/api/v1/runs/{run_id}"
    deadline = time.monotonic() + 105
    while time.monotonic() < deadline:
        run = checked(client.get(path), 200)
        if run["status"] in {"failed", "cancelled", "completed"}:
            assert (
                checked(client.post("/api/v1/runs", json=body, headers=headers), 202)[
                    "run_id"
                ]
                == run_id
            )
            changed = {"component": "qwen-fast", "input": {"text": "A different input"}}
            assert (
                client.post("/api/v1/runs", json=changed, headers=headers).status_code
                == 409
            )
            return (
                run_id,
                run,
                checked(client.get(path + "/telemetry"), 200)["attempts"],
            )
        time.sleep(0.5)
    pytest.fail("Live run did not complete")


def test_live_migrations_runtime_privileges_and_two_owner_isolation() -> None:
    with client_for("isolation-a") as a, client_for("isolation-b") as b:
        a_id, a_run, a_trace = submit(
            a, "symbolic", {"operation": "solve", "expression": "3*x+5=26"}
        )
        b_id, b_run, _ = submit(
            b, "symbolic", {"operation": "arithmetic", "expression": "4*6"}
        )
        assert a_run["result"] == {"result": ["7"]}
        assert b_run["result"] == {"result": "24"}
        assert a_trace[0]["status"] == "completed"
        for client, foreign in ((a, b_id), (b, a_id)):
            assert client.get(f"/api/v1/runs/{foreign}").status_code == 404
            assert client.get(f"/api/v1/runs/{foreign}/telemetry").status_code == 404

    settings = Settings()
    with connect_database(
        settings.database_url,
        row_factory=dict_row,
        connect_timeout=5,
        autocommit=True,
    ) as db:
        privileges = db.execute("""
            SELECT current_user AS identity,rolsuper,rolbypassrls,rolcreaterole,rolcreatedb,
               has_schema_privilege(current_user,'neuroroute','CREATE') AS schema_create,
               has_table_privilege(current_user,'neuroroute.runs','TRUNCATE') AS can_truncate,
               has_table_privilege(current_user,'neuroroute.owners','SELECT') AS can_read_credentials,
               (SELECT pg_get_userbyid(relowner)=current_user
                FROM pg_class WHERE oid='neuroroute.runs'::regclass) AS owns_runs
            FROM pg_roles WHERE rolname=current_user
        """).fetchone()
        assert privileges is not None and privileges.pop("identity") == "neuroroute_app"
        assert not any(privileges.values())
        assert db.execute("""
            SELECT count(*) AS total FROM pg_catalog.pg_class c
            JOIN pg_namespace n ON c.relnamespace=n.oid WHERE n.nspname='neuroroute'
            AND c.relname IN ('runs','node_attempts','run_events','benchmark_runs','benchmark_results')
            AND c.relrowsecurity AND c.relforcerowsecurity
        """).fetchone() == {"total": 5}
        assert db.execute(
            "SELECT count(*) AS total FROM neuroroute.runs"
        ).fetchone() == {"total": 0}
        with db.transaction():
            db.execute(
                "SELECT set_config('neuroroute.owner_id',%s,true)", ("invalid-uuid",)
            )
            assert db.execute(
                "SELECT count(*) AS total FROM neuroroute.runs"
            ).fetchone() == {"total": 0}
        for name, own, foreign in (
            ("isolation-a", a_id, b_id),
            ("isolation-b", b_id, a_id),
        ):
            token = Path(f".runtime/{name}.token").read_text().strip()
            owner = db.execute(
                "SELECT neuroroute.authenticate(%s) AS id",
                (sha256(token.encode()).hexdigest(),),
            ).fetchone()
            assert owner is not None and owner["id"] is not None
            with db.transaction():
                db.execute(
                    "SELECT set_config('neuroroute.owner_id',%s,true)",
                    (str(owner["id"]),),
                )
                assert db.execute(
                    "SELECT id FROM neuroroute.runs WHERE id=%s", (own,)
                ).fetchone()
                assert (
                    db.execute(
                        "SELECT id FROM neuroroute.runs WHERE id=%s", (foreign,)
                    ).fetchone()
                    is None
                )
                assert (
                    db.execute(
                        "UPDATE neuroroute.runs SET status=status WHERE id=%s",
                        (foreign,),
                    ).rowcount
                    == 0
                )
            assert (
                db.execute(
                    "SELECT id FROM neuroroute.runs WHERE id=%s", (own,)
                ).fetchone()
                is None
            )
        with pytest.raises(InsufficientPrivilege), db.transaction(force_rollback=True):
            db.execute("CREATE TABLE neuroroute.phase1_permission_probe (id integer)")
        with pytest.raises(InsufficientPrivilege), db.transaction(force_rollback=True):
            db.execute(
                "ALTER TABLE neuroroute.runs ADD COLUMN phase1_permission_probe integer"
            )


def test_live_minilm_real_vectors() -> None:
    with client_for("isolation-a") as client:
        _, run, trace = submit(
            client, "minilm", {"texts": ["An oak tree", "A solar panel"]}
        )
    assert run["status"] == "completed"
    assert run["result"]["dimensions"] == 384
    vectors = run["result"]["vectors"]
    assert len(vectors) == 2
    assert all(len(v) == 384 and 0.99 < sum(n * n for n in v) < 1.01 for v in vectors)
    assert vectors[0] != vectors[1]
    assert trace[0]["telemetry"]["model"] == "all-minilm:l6-v2"
    assert trace[0]["telemetry"]["model_digest"]


def test_live_shared_ollama_dispatcher_serializes_calls() -> None:
    states = []
    with client_for("isolation-a") as client:
        for component, value in (
            (
                "qwen-strong",
                {
                    "text": "What is the capital of Japan? Answer with one word.",
                    "condition": "request_unload",
                },
            ),
            ("minilm", {"texts": ["A concurrent request"]}),
        ):
            row = checked(
                client.post(
                    "/api/v1/runs",
                    json={"component": component, "input": value},
                    headers={"Idempotency-Key": uuid4().hex},
                ),
                202,
            )
            states.append(f"/api/v1/runs/{row['run_id']}")
        attempts = []
        for path in states:
            deadline = time.monotonic() + 105
            while time.monotonic() < deadline:
                state = checked(client.get(path), 200)
                if state["status"] in {"completed", "failed", "cancelled"}:
                    assert state["status"] == "completed"
                    record = checked(client.get(path + "/telemetry"), 200)
                    attempts.append(record["attempts"][0]["telemetry"])
                    break
                time.sleep(0.5)
            else:
                pytest.fail("Concurrent API run did not complete")
    intervals = sorted(
        (
            datetime.fromisoformat(a["started_at"])
            + timedelta(milliseconds=a["queue_ms"]),
            datetime.fromisoformat(a["finished_at"]),
        )
        for a in attempts
    )
    assert intervals[0][1] <= intervals[1][0] + timedelta(milliseconds=10)


def test_live_paired_baselines_and_resume(tmp_path: Path) -> None:
    with client_for() as client:
        first = tmp_path / "first.jsonl"
        second = tmp_path / "second.jsonl"
        assert sum(collect(client, first)) == 20
        assert collect(client, second) == (0, 20)
    assert first.read_bytes() == second.read_bytes()
    import json

    rows = [json.loads(line) for line in first.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 20
    for route in ("qwen-fast", "qwen-strong"):
        matching = [row for row in rows if row["route"] == route]
        assert len(matching) == 10
        assert sum(row["status"] == "completed" for row in matching) >= 5
        for row in matching:
            assert row["attempts"]
            final = row["attempts"][-1]["telemetry"]
            assert final["wall_ms"] >= 0
            if row["status"] == "completed":
                assert (
                    final["load_ns"] is not None and final["generation_ns"] is not None
                )
                assert final["output_tokens"] > 0
