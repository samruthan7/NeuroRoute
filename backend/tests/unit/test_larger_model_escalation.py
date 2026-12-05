"""Larger-model selector and executor tests with explicit adapter and journal doubles."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.adapters.contracts import Component, Registry
from backend.app.api.graphs import start_graph
from backend.app.execution.graph_compiler import GraphRequest, compile_graph
from backend.app.execution.graph_executor import GraphExecutor
from backend.app.routing.submission import RoutingFailure
from backend.app.schemas import (
    Attempt,
    GenerationInput,
    GenerationOutput,
    NodeResultV1,
    RunBudgetV1,
    Timing,
)


class Journal:
    def __init__(self):
        self.events = []

    async def record(self, graph, kind, node, data):
        self.events.append((kind, node, data))

    async def find(self, owner, *, graph_id):
        return {"event_cursor": len(self.events)}

    async def revise(self, graph, cursor, key, metadata, retained, *, automatic):
        assert automatic
        assert cursor == len(self.events)
        self.events.extend(
            [
                ("escalation.requested", None, metadata),
                ("graph.revised", None, {"retained": retained, "graph": graph}),
            ]
        )
        return True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("initial_answer", "retry_answer", "attempts", "available", "expected"),
    [
        (
            '{"answer":',
            '{"answer":"owl"}',
            12,
            True,
            "structure_valid_semantics_unverified",
        ),
        ('{"answer":', '{"answer":', 12, True, "invalid_json_object"),
        ('{"answer":', None, 5, True, "remaining_budget"),
        ('{"answer":', None, 12, False, "larger_route_infeasible"),
        ('{"answer":"owl"}', None, 12, True, "structure_valid_semantics_unverified"),
    ],
)
async def test_larger_model_flow(
    monkeypatch, initial_answer, retry_answer, attempts, available, expected
):
    called = []
    preview_calls = []
    now = datetime.now(UTC)

    def adapter(component, answer):
        async def execute(value, context):
            assert answer is not None
            called.append(
                (component, context.budget.max_output_tokens, context.deadline)
            )
            return NodeResultV1(
                output=GenerationOutput(answer=answer, stop_reason="stop"),
                attempts=[
                    Attempt(
                        status="completed",
                        timing=Timing(started_at=now, finished_at=now, wall_ms=1),
                    )
                ],
            )

        return Component(
            component,
            "ollama",
            "generation",
            GenerationInput,
            GenerationOutput,
            execute,
        )

    adapters = Registry(
        [adapter("qwen-fast", initial_answer), adapter("qwen-strong", retry_answer)]
    )
    candidate = SimpleNamespace(
        latency=100,
        budget_latency=150,
        latency_estimator="fixture",
        switch_required=True,
        reason_codes=[],
    )

    async def first_route(routing, owner, request, start):
        assert request.allowed_routes == {"qwen-fast"}
        assert request.max_output_tokens == 16
        return SimpleNamespace(
            decision=SimpleNamespace(selected="qwen-fast"), model_dump=lambda **_: {}
        )

    async def retry_route(routing, owner, request, start):
        assert request.allowed_routes == {"qwen-strong"}
        assert request.max_output_tokens == 48
        assert start + request.max_latency_ms / 1000 <= deadline - 1
        preview_calls.append(request)
        return SimpleNamespace(
            decision=SimpleNamespace(
                selected="qwen-strong" if available else None,
                candidates={"qwen-strong": candidate},
            ),
            runtime=SimpleNamespace(
                remaining_ms=55_000, resident_models=["fixture-fast"]
            ),
        )

    monkeypatch.setattr("backend.app.execution.graph_compiler.preview", first_route)
    monkeypatch.setattr("backend.app.api.graphs.preview_route", retry_route)
    clock = asyncio.get_running_loop().time()
    deadline = clock + 60
    request = GraphRequest(
        text="Produce one JSON object.",
        verify_answer=True,
        required_json_fields=("answer",),
        escalation_output_tokens=48,
        budget=RunBudgetV1(max_output_tokens=64),
        max_attempts=attempts,
    )
    routing = SimpleNamespace(registry=adapters)
    graph, _ = await compile_graph(request, routing, uuid4(), clock)
    journal = Journal()
    state = SimpleNamespace(
        graph_store=journal,
        routing=routing,
        registry=adapters,
        graph_jobs={},
        graph_lock=asyncio.Lock(),
        graph_executor=GraphExecutor(adapters, asyncio.Lock()),
    )
    start_graph(state, graph, deadline)
    await state.graph_jobs[graph.id]
    revisions = [data for kind, _, data in journal.events if kind == "graph.revised"]
    assert len(revisions) == (retry_answer is not None)
    assert called[0] == ("qwen-fast", 16, deadline)
    if retry_answer is not None:
        assert called[1:] == [("qwen-strong", 48, deadline)]
        assert revisions[0]["retained"] == {"analysis", "prompt"}
        assert revisions[0]["graph"].parent_revision == 0
        assert revisions[0]["graph"].budget == graph.budget
    assert sum(cap for _, cap, _ in called) <= graph.budget.max_output_tokens
    assert (
        sum(
            kind == "node.started" and node == "analysis"
            for kind, node, _ in journal.events
        )
        == 1
    )
    assert journal.events[-1][0] == "graph.abstained"
    final = journal.events[-1][2]
    assert final["outputs"] == {}
    assert final["verification"]["decision"]["reliability"] is None
    if expected in {"remaining_budget", "larger_route_infeasible"}:
        assert [
            data["reason"]
            for kind, _, data in journal.events
            if kind == "escalation.rejected"
        ] == [expected]
    else:
        assert final["verification"]["features"]["findings"][0]["reason"] == expected
    assert len(preview_calls) == (retry_answer is not None or not available)


@pytest.mark.asyncio
async def test_larger_model_reserve_requires_room_and_explicit_verification_contract():
    for fields, reserve in (((), 1), (("answer",), 64)):
        request = GraphRequest(
            text="Produce JSON.",
            verify_answer=True,
            required_json_fields=fields,
            escalation_output_tokens=reserve,
            budget=RunBudgetV1(max_output_tokens=64),
        )
        with pytest.raises(RoutingFailure) as caught:
            await compile_graph(request, None, uuid4(), 0)
        assert caught.value.code == "invalid_larger_model_reservation"
