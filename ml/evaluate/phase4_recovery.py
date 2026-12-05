"""Development-only recovery panel with a real process kill and crash-prefix fixtures."""

import asyncio
import json
import subprocess
import sys
from contextlib import asynccontextmanager, contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from time import monotonic
from traceback import extract_tb
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import httpx

from backend.app.adapters.registry import create_registry
from backend.app.api.graphs import larger_model_revision, retrieval_revision
from backend.app.config import Settings
from backend.app.execution.dag import revisable_outputs
from backend.app.execution.graph_compiler import GraphRequest, compile_graph
from backend.app.execution.verification import Features, Finding, Status
from backend.app.persistence.connection import DatabaseConnectionError
from backend.app.persistence.database import Database
from backend.app.persistence.graphs import GraphStore

ROOT = Path("artifacts/phase4/recovery-v1")
ORIGIN = "http://127.0.0.1:8000"
CASES = {
    "A": "real backend termination during a gated arithmetic verifier",
    "B": "uncommitted automatic revision followed by journal recovery",
    "C": "committed automatic revision with completed generation checkpoint",
    "D": "uncertain Qwen 7B dispatch crash prefix",
    "E": "uncertain retrieval embedding crash prefix",
    "F": "uncommitted final acceptance and committed terminal control",
}
SPEC = {"version": "phase4-recovery-v1", "cases": CASES, "deadline_seconds": 120}


class Interrupted(Exception):
    pass


class SeedTransaction:
    def __init__(self, connection):
        self.connection = connection

    @asynccontextmanager
    async def transaction(self, owner=None):
        yield self.connection


class AbortedTransaction(Database):
    @asynccontextmanager
    async def transaction(self, owner=None):
        async with super().transaction(owner) as connection:
            yield connection
            raise Interrupted


def api_headers(key):
    token = Path(f".runtime/isolation-{key}.token").read_text().strip()
    return {"Authorization": f"Bearer {token}"}


@contextmanager
def backend(*, pause=False):
    module = "ml.evaluate.phase4_recovery" if pause else "backend.app.main"
    command = [sys.executable, "-m", module, *(["--pause-verifier"] if pause else [])]
    process = subprocess.Popen(
        command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        with httpx.Client(trust_env=False, timeout=1) as client:
            end = monotonic() + 15
            while monotonic() < end and process.poll() is None:
                try:
                    if client.get(ORIGIN + "/healthz").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                import time

                time.sleep(0.4)
            else:
                raise RuntimeError("backend_startup_failed")
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=12)


async def seed(store, owner, registry, case):
    data = {
        "text": f"Recovery fixture {case}",
        "verify_answer": True,
        "budget": {"deadline_seconds": 120, "max_output_tokens": 64},
    }
    if case == "B":
        data["max_attempts"] = 5
    if case in {"A", "F", "F-committed"}:
        data["calculations"] = [{"operation": "arithmetic", "expression": "6*7"}]
    elif case == "E":
        data |= {"document_id": uuid4(), "retrieval_output_tokens": 32}
    else:
        data |= {"required_json_fields": ["answer"], "escalation_output_tokens": 32}
    with patch(
        "backend.app.execution.graph_compiler.preview",
        return_value=SimpleNamespace(
            decision=SimpleNamespace(selected="qwen-fast"), model_dump=lambda **_: {}
        ),
    ):
        graph, _ = await compile_graph(
            GraphRequest(**data), SimpleNamespace(registry=registry), owner, 0
        )
    expiry = datetime.now(UTC) + timedelta(seconds=120)
    key = uuid4().hex
    async with store.database.transaction(owner) as connection:
        seed_store = GraphStore(SeedTransaction(connection))
        assert await seed_store.create(graph, key, {}, expiry)
        await seed_store.record(graph, "graph.started", None, {})
        evidence = [
            {
                "document_id": str(graph.document_id),
                "chunk_id": str(uuid4()),
                "source": "synthetic",
                "content": "The answer is unavailable.",
                "content_hash": sha256(b"The answer is unavailable.").hexdigest(),
            }
        ]
        checkpoints = {
            "analysis": {
                "text": graph.nodes[0].constants["text"],
                "texts": [data["text"]],
                "retry_texts": [data["text"]],
            },
            "calculate-1": {"result": "42"},
            "embed": {"vectors": [[1.0] * 384], "dimensions": 384},
            "retrieve": {"evidence": evidence},
            "prompt": {"text": data["text"], "evidence": evidence},
            "generate": {
                "answer": "INSUFFICIENT EVIDENCE" if case == "E" else '{"answer":',
                "stop_reason": "stop",
            },
            "result": {
                "answer": "Exact result: 42"
                if case in {"A", "F", "F-committed"}
                else '{"answer":'
            },
        }
        for node in graph.nodes:
            await seed_store.record(graph, "node.started", node.id, {})
            await seed_store.record(
                graph, "node.completed", node.id, {"output": checkpoints[node.id]}
            )
        if case != "A":
            await seed_store.record(
                graph, "verification.started", None, {"revision": 0}
            )
            finding = Finding(
                verifier="arithmetic-residual"
                if case.startswith("F")
                else "required-json-fields",
                status=Status.VERIFIED if case.startswith("F") else Status.INVALID,
                reason="zero_residual"
                if case.startswith("F")
                else "invalid_json_object",
                wall_ms=0,
            )
            features = Features(
                revision=0,
                route_id="qwen-fast" if case == "B" else None,
                findings=(finding,),
            )
            await seed_store.record(
                graph, "verification.completed", None, features.model_dump(mode="json")
            )
    if case in {"B", "C", "D", "E"}:
        revised = (
            retrieval_revision(graph) if case == "E" else larger_model_revision(graph)
        )
        retained = revisable_outputs(graph, revised, set(checkpoints), registry)
        row = await store.find(owner, graph_id=graph.id)
        writer = (
            GraphStore(AbortedTransaction(store.database.settings))
            if case == "B"
            else store
        )
        try:
            assert await writer.revise(
                revised,
                row["event_cursor"],
                key,
                {"scenario": case},
                retained,
                automatic=True,
            )
        except Interrupted:
            assert case == "B"
        if case in {"C", "D", "E"}:
            node = "retry-embed" if case == "E" else "generate"
            await store.record(revised, "node.started", node, {})
            if case == "C":
                await store.record(
                    revised,
                    "node.completed",
                    node,
                    {
                        "output": {
                            "answer": '{"answer":"fixture"}',
                            "stop_reason": "stop",
                        }
                    },
                )
    if case == "F-committed":
        await store.record(
            graph,
            "graph.completed",
            None,
            {
                "status": "completed",
                "outputs": {"result": {"answer": "Exact result: 42"}},
            },
        )
    return graph.id, key, GraphRequest(**data)


async def read_journal(store, owner, graph_id):
    for attempt in range(5):
        try:
            return await store.events(owner, graph_id)
        except DatabaseConnectionError:
            if attempt == 4:
                raise
            await asyncio.sleep(0.5)
    raise AssertionError("journal retries exhausted")


async def read(client, path, headers):
    for attempt in range(3):
        try:
            response = await client.get(path, headers=headers)
            if response.status_code != 503 or attempt == 2:
                return response
        except httpx.TransportError:
            if attempt == 2:
                raise
        await asyncio.sleep(0.5)
    raise AssertionError("read retries exhausted")


async def recover(client, store, owner, graph_id, key, request, case):
    path = f"{ORIGIN}/api/v1/graphs/{graph_id}"
    headers = api_headers("a")
    foreign = api_headers("b")
    assert (await read(client, path + "/events", foreign)).status_code == 404
    assert (await client.post(path + "/cancel", headers=foreign)).status_code == 404
    before = await read_journal(store, owner, graph_id)
    async with asyncio.timeout(100):
        while True:
            snapshot = await read(client, path, headers)
            snapshot.raise_for_status()
            if snapshot.json()["status"] in {
                "completed",
                "abstained",
                "failed",
                "timed_out",
                "cancelled",
            }:
                break
            await asyncio.sleep(1)
    response = await read(client, path + "/events", headers)
    response.raise_for_status()
    rows = [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    assert [row["sequence"] for row in rows] == list(range(1, len(rows) + 1))
    assert (
        len(
            [
                row
                for row in rows
                if row["kind"]
                in {
                    "graph.completed",
                    "graph.abstained",
                    "graph.failed",
                    "graph.timed_out",
                    "graph.cancelled",
                }
            ]
        )
        == 1
    )
    assert all(row["kind"] == event["kind"] for row, event in zip(rows, before))
    expected = {
        "A": "abstained",
        "B": "abstained",
        "C": "abstained",
        "D": "failed",
        "E": "failed",
        "F": "completed",
        "F-committed": "completed",
    }
    assert rows[-1]["kind"] == f"graph.{expected[case]}"
    revisions = [row for row in rows if row["kind"] == "graph.revised"]
    requested = [row for row in rows if row["kind"] == "escalation.requested"]
    assert len(revisions) == len(requested) == int(case in {"C", "D", "E"})
    if revisions:
        assert requested[0]["sequence"] + 1 == revisions[0]["sequence"]
        assert (
            revisions[0]["payload"]["definition"]["budget"]
            == request.budget.model_dump()
        )
        assert not any(
            row["kind"] == "node.started"
            and row["node_id"] in revisions[0]["payload"]["retained"]
            for row in rows[len(before) :]
        )
    if case in {"D", "E"}:
        assert any(
            row["payload"].get("status") == "uncertain_after_restart"
            for row in rows[len(before) :]
        )
        assert not any(row["kind"] == "node.started" for row in rows[len(before) :])
    if case == "A":
        assert (
            rows[-1]["payload"]["verification"]["features"]["findings"][0]["reason"]
            == "interrupted_after_restart"
        )
        assert not any(
            row["kind"] == "verification.started" for row in rows[len(before) :]
        )
    if case.startswith("F"):
        assert sum(row["kind"] == "verification.started" for row in rows) == 1
    replay = await client.get(
        path + "/events", headers=headers | {"Last-Event-ID": str(len(rows) - 1)}
    )
    assert [
        json.loads(line[6:])["sequence"]
        for line in replay.text.splitlines()
        if line.startswith("data: ")
    ] == [len(rows)]
    again = await client.post(
        f"{ORIGIN}/api/v1/graphs/execute",
        headers=headers | {"Idempotency-Key": key},
        json=request.model_dump(mode="json", exclude_defaults=True),
    )
    assert again.json() == {"graph_id": str(graph_id), "status": expected[case]}
    assert len(await read_journal(store, owner, graph_id)) == len(rows)
    return {
        "case": case,
        "graph_id": str(graph_id),
        "prefix_length": len(before),
        "events": rows,
        "external_termination_confirmed": False,
    }


async def main():
    config = Settings()
    db = Database(config)
    for attempt in range(3):
        try:
            owner = await db.authenticate(
                api_headers("a")["Authorization"].split(" ", 1)[1]
            )
            break
        except DatabaseConnectionError:
            if attempt == 2:
                raise
            print("Transient initial authentication connection failure", flush=True)
            await asyncio.sleep(1)
    assert owner is not None
    store = GraphStore(db)

    async def unused(*args, **kwargs):
        raise AssertionError("seed compiler must not dispatch")

    registry = create_registry(SimpleNamespace(settings=config, execute=unused))
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "protocol.json").write_bytes((json.dumps(SPEC, indent=2) + "\n").encode())
    with (ROOT / "live.jsonl").open("x", encoding="utf-8") as stream:
        async with httpx.AsyncClient(trust_env=False, timeout=120) as client:
            graph, key, request = await seed(store, owner, registry, "A")
            (ROOT / "restart-attempt.json").write_text(
                json.dumps({"graph_id": str(graph), "stage": "before_backend_start"})
                + "\n",
                encoding="utf-8",
            )
            with backend(pause=True) as paused:
                path = f"{ORIGIN}/api/v1/graphs/{graph}"
                (await read(client, path, api_headers("a"))).raise_for_status()
                async with asyncio.timeout(65):
                    while not any(
                        event["kind"] == "verification.started"
                        for event in await read_journal(store, owner, graph)
                    ):
                        (await read(client, path, api_headers("a"))).raise_for_status()
                        await asyncio.sleep(0.3)
                assert paused.poll() is None
                (ROOT / "restart-attempt.json").write_text(
                    json.dumps(
                        {
                            "graph_id": str(graph),
                            "stage": "verification_started",
                            "interruption": "terminate_backend_process",
                        }
                    )
                    + "\n",
                    encoding="utf-8",
                )
            with backend():
                for case in (*CASES, "F-committed"):
                    if case != "A":
                        graph, key, request = await seed(store, owner, registry, case)
                    result = await recover(
                        client, store, owner, graph, key, request, case
                    )
                    stream.write(json.dumps(result) + "\n")
                    stream.flush()
                    print(case, result["events"][-1]["kind"], flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--pause-verifier"]:
        from backend.app.execution import graph_executor
        from backend.app.main import main as serve

        async def wait(*args, **kwargs):
            await asyncio.Future()

        graph_executor.check_graph_answer = wait
        serve()
    else:
        try:
            with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
                runner.run(main())
        except Exception as exc:  # noqa: BLE001 - safe CLI diagnostics
            print(
                "Recovery panel failed:",
                type(exc).__name__,
                exc.response.status_code
                if isinstance(exc, httpx.HTTPStatusError)
                else None,
                [
                    (frame.name, frame.lineno)
                    for frame in extract_tb(exc.__traceback__)
                    if "phase4_recovery" in frame.filename
                ],
            )
            raise SystemExit(1) from None
