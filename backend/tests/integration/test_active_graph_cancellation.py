"""Active cancellation against the real restricted journal with controlled stage gates."""

import asyncio
import json
import os
import subprocess
import threading
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic, sleep
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest

from backend.app.adapters.contracts import Component, Registry
from backend.app.adapters.ollama import Ollama
from backend.app.adapters.symbolic import Symbolic
from backend.app.api.graphs import cancel
from backend.app.config import Settings
from backend.app.execution.graph_executor import GraphExecutor
from backend.app.execution.guard import ProcessGuard
from backend.app.main import create_app
from backend.app.persistence.database import Database
from backend.app.persistence.graphs import GraphStore, content_hash
from backend.app.schemas import (
    Attempt,
    EmbeddingInput,
    EmbeddingOutput,
    GenerationInput,
    GenerationOutput,
    NodeResultV1,
    SymbolicInput,
    SymbolicOutput,
    Timing,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("NEUROROUTE_PHASE4_LIVE_TESTS") != "1",
    reason="requires restricted development PostgreSQL credentials",
)


def auth(owner):
    token = Path(f".runtime/isolation-{owner}.token").read_text().strip()
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    "phase", ["deterministic", "nli", "pending", "strong", "retrieval"]
)
def test_active_cancellation(phase, monkeypatch):
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(exercise(phase, monkeypatch))


def test_cancel_real_larger_model_dispatch(monkeypatch):
    if os.environ.get("NEUROROUTE_CONSOLIDATED_LIVE") == "1":
        check_cancel_real_larger_model_through_running_api()
        return

    async def run():
        config = Settings()
        with ProcessGuard() as guard:
            async with httpx.AsyncClient(
                base_url=config.ollama_base_url, timeout=100, trust_env=False
            ) as client:
                ollama = Ollama(config, client, guard.marker)
                try:
                    await exercise("strong-live", monkeypatch, ollama)
                finally:
                    await ollama.close()

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(run())


def check_cancel_real_larger_model_through_running_api():
    origin = "http://127.0.0.1:8000/api/v1/graphs"
    owner = auth("a")
    payload = {
        "text": (
            "Return only one JSON object. The field answer must contain a detailed "
            "150-word explanation of how a public library organizes its collection. "
            "The field examples must contain six examples of book categories."
        ),
        "verify_answer": True,
        "required_json_fields": ["answer", "examples"],
        "escalation_output_tokens": 126,
        "budget": {"deadline_seconds": 120, "max_output_tokens": 128},
    }
    with httpx.Client(trust_env=False, timeout=20, headers=owner) as client:
        submitted = client.post(
            origin + "/execute", json=payload, headers={"Idempotency-Key": uuid4().hex}
        )
        assert submitted.status_code == 202
        path = f"{origin}/{submitted.json()['graph_id']}"
        deadline = monotonic() + 100
        while monotonic() < deadline:
            snapshot = client.get(path + "/verification")
            assert snapshot.status_code == 200
            current = snapshot.json()
            assert current["status"] not in {
                "completed",
                "abstained",
                "failed",
                "timed_out",
                "cancelled",
            }
            if (
                any(e["kind"] == "graph.revised" for e in current["events"])
                and Path(".runtime/ollama.inflight").exists()
            ):
                break
            sleep(0.15)
        else:
            pytest.fail("No active larger-model dispatch observed before cancellation")
        cancelled = client.post(path + "/cancel")
        assert (
            cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
        )
        replay = client.get(path + "/events")
        replay.raise_for_status()
        events = [
            json.loads(line[6:])
            for line in replay.text.splitlines()
            if line.startswith("data: ")
        ]
        assert events[-1]["kind"] == "graph.cancelled"
        assert events[-1]["payload"]["external_termination_confirmed"] is False
        assert sum(e["kind"] == "graph.revised" for e in events) == 1
        assert sum(e["kind"] == "verification.completed" for e in events) == 1
        while Path(".runtime/ollama.inflight").exists() and monotonic() < deadline + 30:
            sleep(0.25)
        assert not Path(".runtime/ollama.inflight").exists()


async def exercise(phase, monkeypatch, ollama=None):
    db = Database(Settings())
    store = GraphStore(db)
    app = create_app()
    document = uuid4()
    loop = asyncio.get_running_loop()
    entered = asyncio.Event()
    release_response = asyncio.Event()
    provider_response_seen = asyncio.Event()
    provider_responded_before_cancel = None
    if ollama is not None:

        async def request_started(request):
            if request.url.path == "/api/generate":
                dispatched.append("qwen-strong")
                entered.set()

        async def response_paused(response):
            if response.request.url.path == "/api/generate":
                provider_response_seen.set()
                await release_response.wait()

        ollama.client.event_hooks["request"].append(request_started)
        ollama.client.event_hooks["response"].append(response_paused)
    gate_release = threading.Event()
    process_list = []
    dispatched = []
    real_popen = subprocess.Popen
    symbolic_processes = 0
    now = datetime.now(UTC)

    def observe_process(command, *args, **kwargs):
        nonlocal symbolic_processes
        process = real_popen(command, *args, **kwargs)
        if "backend.app.adapters.symbolic_worker" in command:
            symbolic_processes += 1
        pause = (
            phase == "deterministic"
            and "backend.app.adapters.symbolic_worker" in command
            and symbolic_processes == 2
        ) or (phase == "nli" and "backend.app.execution.nli" in command)
        if pause:
            process_list.append(process)
            loop.call_soon_threadsafe(entered.set)
            gate_release.wait(timeout=15)
        return process

    if phase in {"deterministic", "nli"}:
        monkeypatch.setattr(subprocess, "Popen", observe_process)

    async def halt(name):
        dispatched.append(name)
        entered.set()
        await asyncio.Future()

    def node_result(value):
        return NodeResultV1(
            output=value,
            attempts=[
                Attempt(
                    status="completed",
                    timing=Timing(started_at=now, finished_at=now, wall_ms=0),
                )
            ],
        )

    async def generate(value, context):
        dispatched.append("qwen-fast")
        answer = "COBALT FINCH" if phase == "nli" else "INSUFFICIENT EVIDENCE"
        if phase in {"pending", "strong", "strong-live"}:
            answer = '{"answer":'
        return node_result(GenerationOutput(answer=answer, stop_reason="stop"))

    async def strong(value, context):
        if ollama is not None:
            return await ollama.execute(value, context, "qwen2.5:7b")
        await halt("qwen-strong")

    async def embed(value, context):
        dispatched.append("minilm")
        return node_result(EmbeddingOutput(vectors=[[1.0] * 384]))

    async def route(*args):
        return SimpleNamespace(
            decision=SimpleNamespace(selected="qwen-fast"), model_dump=lambda **_: {}
        )

    async def strong_route(*args):
        if phase == "pending":
            await halt("pending_route")
        candidate = SimpleNamespace(
            latency=10,
            budget_latency=20,
            latency_estimator="fixture",
            switch_required=False,
            reason_codes=[],
        )
        return SimpleNamespace(
            decision=SimpleNamespace(
                selected="qwen-strong", candidates={"qwen-strong": candidate}
            ),
            runtime=SimpleNamespace(remaining_ms=50_000, resident_models=None),
        )

    async def retrieve(
        owner, document_id, vector, *, excluded_hashes=(), before_dispatch=None
    ):
        assert document_id == document
        if before_dispatch:
            await before_dispatch()
        if excluded_hashes:
            await halt("retry_retrieve")
        content = (
            "The call sign is COBALT FINCH."
            if phase == "nli"
            else "No call sign is supplied."
        )
        return [
            {
                "document_id": str(document),
                "chunk_id": str(uuid4()),
                "source": "fixture",
                "content": content,
                "content_hash": content_hash(content),
            }
        ]

    async def has_document(owner, document_id):
        return document_id == document

    monkeypatch.setattr("backend.app.execution.graph_compiler.preview", route)
    monkeypatch.setattr("backend.app.api.graphs.preview_route", strong_route)
    monkeypatch.setattr(store, "retrieve", retrieve)
    monkeypatch.setattr(store, "has_document", has_document)
    registry = Registry(
        [
            Component(
                "symbolic",
                "isolated_cpu",
                "math",
                SymbolicInput,
                SymbolicOutput,
                Symbolic().execute,
            ),
            Component(
                "minilm", "ollama", "embedding", EmbeddingInput, EmbeddingOutput, embed
            ),
            Component(
                "qwen-fast",
                "ollama",
                "generate",
                GenerationInput,
                GenerationOutput,
                generate,
            ),
            Component(
                "qwen-strong",
                "ollama",
                "generate",
                GenerationInput,
                GenerationOutput,
                strong,
            ),
        ]
    )
    app.state.database = db
    app.state.graph_store = store
    app.state.registry = registry
    app.state.routing = SimpleNamespace(registry=registry)
    app.state.graph_jobs = {}
    app.state.graph_lock = asyncio.Lock()
    app.state.graph_executor = GraphExecutor(registry, asyncio.Lock())

    body = {
        "text": "What is the call sign?",
        "verify_answer": True,
        "budget": {"deadline_seconds": 120, "max_output_tokens": 64},
    }
    if phase == "deterministic":
        body["calculations"] = [{"operation": "arithmetic", "expression": "6*7"}]
    elif phase in {"nli", "retrieval"}:
        body["document_id"] = str(document)
        if phase == "retrieval":
            body["retrieval_output_tokens"] = 32
    else:
        body["required_json_fields"] = ["answer"]
        body["escalation_output_tokens"] = 32

    owner = auth("a")
    other = auth("b")
    owner_id = (
        await db.authenticate(owner["Authorization"].split(" ", 1)[1])
        if phase == "deterministic"
        else None
    )
    graph_key = {"Idempotency-Key": uuid4().hex}
    base = "/api/v1/graphs"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            f"{base}/execute", json=body, headers=owner | graph_key
        )
        assert response.status_code == 202
        graph_id = response.json()["graph_id"]
        path = f"{base}/{graph_id}"
        task = app.state.graph_jobs[UUID(graph_id)]
        try:
            await asyncio.wait_for(entered.wait(), 80)
            if phase == "deterministic":
                # Avoid spending the symbolic worker's five-second window on
                # extra authenticated reads before the owner action.
                cursor = None
                assert owner_id
                cancelled = await cancel(
                    UUID(graph_id), SimpleNamespace(app=app), owner_id
                )
                assert cancelled["status"] == "cancelled"
                before = await client.get(path, headers=owner)
                assert (await client.post(path + "/cancel", headers=owner)).json()[
                    "status"
                ] == "cancelled"
                assert (
                    await client.post(path + "/cancel", headers=other)
                ).status_code == 404
            else:
                before = await client.get(path, headers=owner)
                assert before.status_code == 200
                assert before.json()["status"] == "running"
                cursor = before.json()["event_cursor"]
                assert (
                    await client.post(path + "/cancel", headers=other)
                ).status_code == 404
                # Concurrent owner requests may commit only one terminal event.
                responses = await asyncio.gather(
                    *(client.post(path + "/cancel", headers=owner) for _ in range(2))
                )
                assert all(
                    r.status_code == 200 and r.json()["status"] == "cancelled"
                    for r in responses
                )
            if ollama is not None:
                provider_responded_before_cancel = provider_response_seen.is_set()
        finally:
            gate_release.set()
            release_response.set()
            await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 20)

        for suffix in ("", "/verification", "/nodes", "/events"):
            assert (await client.get(path + suffix, headers=other)).status_code == 404
        original = await client.post(
            f"{base}/execute", json=body, headers=owner | graph_key
        )
        assert original.json()["status"] == "cancelled"
        assert original.json()["graph_id"] == graph_id
        full = await client.get(path + "/events", headers=owner)
        rows = [
            json.loads(line[6:])
            for line in full.text.splitlines()
            if line.startswith("data: ")
        ]
        if cursor is None:
            cursor = next(
                row["sequence"] for row in rows if row["kind"] == "verification.started"
            )
        replay = await client.get(
            path + "/events", headers=owner | {"Last-Event-ID": str(cursor)}
        )
        tail = [
            json.loads(line[6:])
            for line in replay.text.splitlines()
            if line.startswith("data: ")
        ]
        assert [row["sequence"] for row in rows] == list(range(1, len(rows) + 1))
        assert [row["sequence"] for row in tail] == [
            row["sequence"] for row in rows if row["sequence"] > cursor
        ]
        kinds = [row["kind"] for row in rows]
        assert kinds.count("graph.cancelled") == 1 and kinds[-1] == "graph.cancelled"
        assert rows[-1]["payload"]["external_termination_confirmed"] is False
        assert sum(row["kind"] == "node.completed" for row in rows) >= 2
        assert kinds.count("verification.completed") == (
            phase in {"pending", "strong", "strong-live", "retrieval"}
        )
        assert kinds.count("graph.revised") == (
            phase in {"strong", "strong-live", "retrieval"}
        )
        if "graph.revised" in kinds:
            pos = kinds.index("graph.revised")
            assert kinds[pos - 1] == "escalation.requested"
            assert (
                rows[pos]["payload"]["definition"]["budget"]
                == before.json()["definition"]["budget"]
            )
        if process_list:
            assert process_list[0].poll() is not None
        assert dispatched.count("qwen-strong") == (phase in {"strong", "strong-live"})
        if phase == "retrieval":
            assert dispatched == ["minilm", "qwen-fast", "minilm", "retry_retrieve"]
        response_seen_after = None
        if ollama is not None:
            assert ollama.inflight is not None
            provider_response = await asyncio.wait_for(
                asyncio.shield(ollama.inflight), 90
            )
            assert provider_response.is_success
            assert provider_response.json()["model"] == "qwen2.5:7b"
            assert not ollama.marker.exists()
            response_seen_after = True
        evidence = os.getenv("NEUROROUTE_CANCELLATION_EVIDENCE")
        if evidence:
            with Path(evidence).open("a", encoding="utf-8") as stream:  # noqa: ASYNC230 - local fixture artifact
                stream.write(
                    json.dumps(
                        {
                            "phase": phase,
                            "graph_id": graph_id,
                            "events": [
                                {
                                    "kind": row["kind"],
                                    "sequence": row["sequence"],
                                    "node_id": row["node_id"],
                                }
                                for row in rows
                            ],
                            "resumed_sequences": [row["sequence"] for row in tail],
                            "initial_expiry": rows[0]["payload"]["expires"],
                            "worker_exit_observed": bool(process_list),
                            "provider_response_seen_before_cancel_returned": provider_responded_before_cancel,
                            "provider_response_drained": response_seen_after,
                            "external_termination_confirmed": False,
                            "other_owner_status": 404,
                        }
                    )
                    + "\n"
                )
