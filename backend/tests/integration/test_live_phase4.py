"""Opt-in live Phase 4 graph checks against the documented local API."""

import os
import time
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("NEUROROUTE_PHASE4_LIVE_TESTS") != "1",
    reason="requires the local NeuroRoute API and its development services",
)


def test_real_arithmetic_candidate_exact_final_answer():
    origin = "http://127.0.0.1:8000/api/v1/graphs"
    headers = {
        owner: {
            "Authorization": "Bearer "
            + Path(f".runtime/isolation-{owner}.token").read_text().strip()
        }
        for owner in ("a", "b")
    }
    # Fixed arithmetic case, independent of the frozen corpus.
    payload = {
        "text": "Evaluate this exact rational expression.",
        "calculations": [
            {
                "operation": "arithmetic",
                "expression": "(9973*9931+9217)/(11*13)",
            }
        ],
        "verify_answer": True,
        "generate_arithmetic_candidate": True,
        "budget": {"deadline_seconds": 120, "max_output_tokens": 64},
    }
    key = str(uuid4())
    with httpx.Client(timeout=20, trust_env=False) as client:
        response = client.post(
            f"{origin}/execute",
            json=payload,
            headers=headers["a"] | {"Idempotency-Key": key},
        )
        response.raise_for_status()
        graph = response.json()["graph_id"]
        path = f"{origin}/{graph}"
        assert (
            client.get(f"{path}/verification", headers=headers["b"]).status_code == 404
        )
        until = time.monotonic() + 125
        while time.monotonic() < until:
            response = client.get(f"{path}/verification", headers=headers["a"])
            response.raise_for_status()
            result = response.json()
            if result["status"] in {"completed", "abstained", "failed", "timed_out"}:
                break
            time.sleep(0.5)
        assert result["status"] == "completed"
        events = result["events"]
        findings = [
            event["payload"]["findings"][0]
            for event in events
            if event["kind"] == "verification.completed"
        ]
        assert findings[-1]["status"] == "verified"
        revisions = [event for event in events if event["kind"] == "graph.revised"]
        if findings[0]["status"] == "verified":
            assert revisions == []
        else:
            assert len(revisions) == 1
            requested = [
                event for event in events if event["kind"] == "escalation.requested"
            ]
            assert len(requested) == 1
            assert requested[0]["sequence"] + 1 == revisions[0]["sequence"]
            assert revisions[0]["payload"]["retained"] == ["analysis"]
            assert revisions[0]["payload"]["definition"]["parent_revision"] == 0
            assert result["result"]["outputs"]["result"]["answer"] == (
                f"Exact result: {(9973 * 9931 + 9217)}/{(11 * 13)}"
            )
        cursor = events[0]["sequence"]
        replay = client.get(
            f"{path}/events", headers=headers["a"] | {"Last-Event-ID": str(cursor)}
        )
        replay.raise_for_status()
        assert f"id: {cursor}\n" not in replay.text
        assert "event: verification.completed" in replay.text
        assert "event: graph.completed" in replay.text
        print(
            {
                "graph_id": graph,
                "findings": findings,
                "revision_count": len(revisions),
                "final_answer": result["result"]["outputs"]["result"]["answer"],
            }
        )


def test_pinned_cpu_nli_runs_under_the_server_selector_loop():
    import asyncio

    from backend.app.execution.nli import Batch, Pair, check_in_worker

    async def classify():
        observed = await check_in_worker(
            Batch(
                pairs=(
                    Pair(
                        premise="A child is eating an apple.",
                        claim="Someone is eating fruit.",
                    ),
                    Pair(
                        premise="A child is eating an apple.",
                        claim="Nobody is eating anything.",
                    ),
                )
            ),
            asyncio.get_running_loop().time() + 10,
        )
        assert [prediction.label for prediction in observed.predictions] == [
            "entailment",
            "contradiction",
        ]

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(classify())


@pytest.mark.parametrize(
    "cancel_first",
    [True, False, None],
    ids=["cancel-first", "revision-first", "concurrent"],
)
def test_live_automatic_revision_and_cancel_fence(cancel_first):
    import asyncio

    from psycopg import Error

    try:
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(check_automatic_revision_and_cancel_fence(cancel_first))
    except Error as exc:
        pytest.fail(f"Database fixture failed: {type(exc).__name__}", pytrace=False)


async def check_automatic_revision_and_cancel_fence(cancel_first):
    from datetime import UTC, datetime, timedelta

    from backend.app.api.graphs import arithmetic_revision, journal
    from backend.app.config import Settings
    from backend.app.execution.dag import Graph, Node
    from backend.app.persistence.database import Database
    from backend.app.persistence.graphs import GraphStore, InactiveGraph
    from backend.app.schemas import RunBudgetV1

    database = Database(Settings())
    owner, other = [
        await database.authenticate(
            Path(f".runtime/isolation-{key}.token").read_text().strip()
        )
        for key in ("a", "b")
    ]
    assert owner is not None and other is not None and owner != other
    store = GraphStore(database)
    graph_id = uuid4()
    now = datetime.now(UTC)
    expires = now + timedelta(seconds=90)
    graph = Graph(
        id=graph_id,
        run_id=graph_id,
        owner_id=owner,
        task_ref="phase4-cancel-fixture",
        family="language",
        created_at=now,
        verify_answer=True,
        verification_expression="2+2",
        budget=RunBudgetV1(),
        outputs=("analysis",),
        nodes=(Node(id="analysis", operation="analysis", output=("text", "texts")),),
    )
    assert await store.create(graph, uuid4().hex, {}, expires)
    await store.record(graph, "graph.started", None, {})
    await store.record(graph, "node.completed", "analysis", {"output": {"text": "2+2"}})
    await store.record(graph, "verification.completed", None, {"revision": 0})
    snapshot = await store.find(owner, graph_id=graph_id)
    assert snapshot is not None
    revised = arithmetic_revision(graph)
    assert await store.cancel(other, graph_id) == (None, False)
    assert await store.events(other, graph_id) == []

    async def revise():
        return await store.revise(
            revised,
            snapshot["event_cursor"],
            "phase4-cancel-fixture",
            {"revision": 0, "action": "symbolic_correction"},
            {"analysis"},
            automatic=True,
        )

    if cancel_first is None:
        import asyncio

        revised_before_cancel, cancelled = await asyncio.gather(
            revise(), store.cancel(owner, graph_id)
        )
        assert cancelled == ("cancelled", True)
        cancel_first = not revised_before_cancel
    elif cancel_first:
        assert await store.cancel(owner, graph_id) == ("cancelled", True)
        assert await revise() is False
    else:
        assert await revise() is True
        assert await revise() is False
        assert await store.cancel(owner, graph_id) == ("cancelled", True)

    assert await store.cancel(owner, graph_id) == ("cancelled", False)
    with pytest.raises(InactiveGraph):
        await store.record(revised, "node.started", "calculate-1", {})
    events = await store.events(owner, graph_id)
    kinds = [event["kind"] for event in events]
    assert (
        kinds.count("escalation.requested")
        == kinds.count("graph.revised")
        == (not cancel_first)
    )
    if not cancel_first:
        assert kinds.index("escalation.requested") + 1 == kinds.index("graph.revised")
    assert kinds[-1] == "graph.cancelled"
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    recovered, original_expiry, completed, uncertain, _ = journal(snapshot, events)
    assert recovered.revision == (0 if cancel_first else 1)
    assert original_expiry == expires
    assert completed == {"analysis": {"text": "2+2"}}
    assert not uncertain
