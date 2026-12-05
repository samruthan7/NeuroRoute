"""Phase 3 unit checks. Adapter doubles are explicit."""

import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.adapters.contracts import Component, Registry
from backend.app.execution.dag import Binding, revisable_outputs, validate
from backend.app.execution.graph_compiler import GraphRequest, compile_graph
from backend.app.execution.graph_executor import GraphExecutor
from backend.app.schemas import (
    EmbeddingInput,
    EmbeddingOutput,
    GenerationInput,
    GenerationOutput,
    SymbolicInput,
    SymbolicOutput,
)


async def unused(*args):
    raise AssertionError("unexpected adapter call")


def registry(symbolic=unused):
    return Registry(
        [
            Component(
                "symbolic",
                "isolated_cpu",
                "math",
                SymbolicInput,
                SymbolicOutput,
                symbolic,
            ),
            Component(
                "qwen-fast",
                "ollama",
                "generation",
                GenerationInput,
                GenerationOutput,
                unused,
            ),
            Component(
                "minilm", "ollama", "embedding", EmbeddingInput, EmbeddingOutput, unused
            ),
        ]
    )


def test_compiler_shapes(monkeypatch):
    class Decision:
        decision = SimpleNamespace(selected="qwen-fast")

        def model_dump(self, **kwargs):
            return {}

    async def route(*args):
        return Decision()

    monkeypatch.setattr("backend.app.execution.graph_compiler.preview", route)
    calculation = SymbolicInput(operation="arithmetic", expression="2+2")

    async def check():
        routing = SimpleNamespace(registry=registry())
        owner = uuid4()
        shapes = set()
        for metadata in (
            {},
            {"calculations": (calculation,)},
            {"calculations": (calculation,), "explain": True},
            {"document_id": uuid4()},
            {"calculations": (calculation, calculation)},
        ):
            request = GraphRequest(text="Development prompt", **metadata)
            graph, _ = await compile_graph(request, routing, owner, 0)
            repeat, _ = await compile_graph(request, routing, owner, 0)
            assert graph.nodes == repeat.nodes
            assert graph.task_ref == repeat.task_ref
            order = validate(graph, routing.registry)
            assert order[-1] == "result"
            shapes.add(
                tuple(
                    tuple(order.index(parent) for parent in node.dependencies)
                    for node in graph.nodes
                )
            )
        assert len(shapes) == 5

    asyncio.run(check())


def test_validation_and_revision():
    async def check():
        adapters = registry()
        graph, _ = await compile_graph(
            GraphRequest(
                text="Add",
                calculations=(SymbolicInput(operation="arithmetic", expression="2+2"),),
            ),
            SimpleNamespace(registry=adapters),
            uuid4(),
            0,
        )
        analysis, calculate, result = graph.nodes
        cycle = analysis.model_copy(update={"dependencies": ("result",)})
        with pytest.raises(ValueError, match="graph_cycle"):
            validate(
                graph.model_copy(update={"nodes": (cycle, calculate, result)}), adapters
            )
        bad = result.model_copy(
            update={"inputs": {"exact": Binding(node=calculate.id, field="unknown")}}
        )
        with pytest.raises(ValueError, match="incompatible_binding"):
            validate(
                graph.model_copy(update={"nodes": (analysis, calculate, bad)}), adapters
            )
        replacement = calculate.model_copy(
            update={"constants": {"operation": "arithmetic", "expression": "8/2"}}
        )
        revised = graph.model_copy(
            update={
                "nodes": (analysis, replacement, result),
                "revision": 1,
                "parent_revision": 0,
                "revision_reason": "MANUAL_REPLACEMENT",
            }
        )
        assert revisable_outputs(
            graph, revised, set(validate(graph, adapters)), adapters
        ) == {"analysis"}

    asyncio.run(check())


def test_independent_nodes_and_failed_dependency():
    async def check():
        from datetime import UTC, datetime

        from backend.app.schemas import Attempt, NodeResultV1, Timing

        entered = 0
        both = asyncio.Event()

        async def symbolic(value, context):
            nonlocal entered
            entered += 1
            if entered == 2:
                both.set()
            await both.wait()
            now = datetime.now(UTC)
            timing = Timing(started_at=now, finished_at=now, wall_ms=0)
            if value.expression == "1/0":
                return NodeResultV1(
                    attempts=[
                        Attempt(
                            status="failed",
                            error_code="invalid_expression",
                            timing=timing,
                        )
                    ]
                )
            return NodeResultV1(
                output=SymbolicOutput(result="4"),
                attempts=[Attempt(status="completed", timing=timing)],
            )

        adapters = registry(symbolic)
        graph, _ = await compile_graph(
            GraphRequest(
                text="Two calculations",
                calculations=(
                    SymbolicInput(operation="arithmetic", expression="2+2"),
                    SymbolicInput(operation="arithmetic", expression="1/0"),
                ),
            ),
            SimpleNamespace(registry=adapters),
            uuid4(),
            0,
        )
        events = []

        async def record(kind, node, payload):
            events.append((kind, node))

        result = await GraphExecutor(adapters, asyncio.Lock()).execute(
            graph,
            asyncio.get_running_loop().time() + 2,
            record,
            unused,
        )
        assert entered == 2
        assert result["status"] == "failed"
        assert ("node.skipped", "result") in events

    asyncio.run(check())
