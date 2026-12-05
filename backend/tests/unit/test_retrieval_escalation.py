"""Regression checks for bounded additional retrieval using explicit doubles."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.adapters.contracts import Component, Registry
from backend.app.api.graphs import retrieval_revision
from backend.app.execution.dag import revisable_outputs
from backend.app.execution.graph_compiler import GraphRequest, compile_graph
from backend.app.execution.graph_executor import NoAdditionalEvidence, internal
from backend.app.execution.verification import (
    Features,
    Finding,
    Status,
    retrieval_trigger,
)
from backend.app.schemas import (
    EmbeddingInput,
    EmbeddingOutput,
    GenerationInput,
    GenerationOutput,
    RunBudgetV1,
)


@pytest.mark.asyncio
async def test_retrieval_revision_preserves_ancestors_and_budget(monkeypatch):
    async def unused(*args):
        raise AssertionError("adapter should not run during graph construction")

    async def route(*args):
        return SimpleNamespace(
            decision=SimpleNamespace(selected="qwen-fast"), model_dump=lambda **_: {}
        )

    monkeypatch.setattr("backend.app.execution.graph_compiler.preview", route)
    registry = Registry(
        [
            Component(
                "minilm", "ollama", "embedding", EmbeddingInput, EmbeddingOutput, unused
            ),
            Component(
                "qwen-fast",
                "ollama",
                "generation",
                GenerationInput,
                GenerationOutput,
                unused,
            ),
        ]
    )
    original, _ = await compile_graph(
        GraphRequest(
            text="Which call sign?",
            document_id=uuid4(),
            verify_answer=True,
            retrieval_output_tokens=48,
            budget=RunBudgetV1(max_output_tokens=96),
        ),
        SimpleNamespace(registry=registry),
        uuid4(),
        0,
    )
    revised = retrieval_revision(original)
    assert revisable_outputs(
        original, revised, {node.id for node in original.nodes}, registry
    ) == {"analysis", "embed", "retrieve", "prompt"}
    assert original.budget == revised.budget
    assert (
        sum(node.output_tokens for graph in (original, revised) for node in graph.nodes)
        == 96
    )
    assert len(original.nodes) + 4 + 2 == original.max_attempts
    features = Features(
        revision=0,
        findings=(
            Finding(
                verifier="evidence-nli",
                status=Status.INCONCLUSIVE,
                reason="missing_answer_evidence",
                wall_ms=0,
            ),
        ),
    )
    assert retrieval_trigger(original, features)
    assert not retrieval_trigger(revised, features)
    assert not retrieval_trigger(original, features.model_copy(update={"findings": ()}))


@pytest.mark.asyncio
@pytest.mark.parametrize("new_excerpt", [None, "The call sign is COBALT FINCH."])
async def test_retry_excludes_identical_excerpt(new_excerpt):
    seen = {
        "chunk_id": "previous",
        "content_hash": "same",
        "content": "Previous excerpt.",
    }

    async def retrieve(vector, hashes):
        assert len(vector) == 384 and hashes == ("same",)
        rows = [seen | {"chunk_id": "duplicate", "content_hash": "other"}]
        if new_excerpt:
            rows.append(
                {"chunk_id": "new", "content_hash": "new", "content": new_excerpt}
            )
        return rows

    data = {"vectors": [[1] * 384], "question": "Which call sign?", "previous": [seen]}
    if new_excerpt is None:
        with pytest.raises(NoAdditionalEvidence):
            await internal("retrieve_more", data, retrieve)
    else:
        output = await internal("retrieve_more", data, retrieve)
        assert output["evidence"][0]["chunk_id"] == "new"
        assert new_excerpt in output["text"]


@pytest.mark.asyncio
async def test_attempt_budget_denies_retry_before_dispatch(monkeypatch):
    import asyncio
    from datetime import UTC, datetime

    from backend.app.api.graphs import start_graph
    from backend.app.execution.graph_executor import GraphExecutor
    from backend.app.schemas import Attempt, NodeResultV1, Timing

    invoked = []
    events = []
    now = datetime.now(UTC)
    document = uuid4()
    vector = [1.0] * 384

    async def generate(value, context):
        invoked.append("generate")
        return NodeResultV1(
            output=GenerationOutput(answer="INSUFFICIENT EVIDENCE", stop_reason="stop"),
            attempts=[
                Attempt(
                    status="completed",
                    timing=Timing(started_at=now, finished_at=now, wall_ms=0),
                )
            ],
        )

    async def embed(value, context):
        invoked.append("embed")
        return NodeResultV1(
            output=EmbeddingOutput(vectors=[vector]),
            attempts=[
                Attempt(
                    status="completed",
                    timing=Timing(started_at=now, finished_at=now, wall_ms=0),
                )
            ],
        )

    async def route(*args):
        return SimpleNamespace(
            decision=SimpleNamespace(selected="qwen-fast"), model_dump=lambda **_: {}
        )

    async def retrieve(owner, document_id, query, **kwargs):
        from backend.app.persistence.graphs import content_hash

        assert document_id == document and query == vector
        text = "No call sign is listed."
        return [
            {
                "document_id": str(document),
                "chunk_id": str(uuid4()),
                "source": "fixture",
                "content": text,
                "content_hash": content_hash(text),
            }
        ]

    async def record(graph, kind, node, payload):
        events.append((kind, payload))

    monkeypatch.setattr("backend.app.execution.graph_compiler.preview", route)
    registry = Registry(
        [
            Component(
                "minilm", "ollama", "embedding", EmbeddingInput, EmbeddingOutput, embed
            ),
            Component(
                "qwen-fast",
                "ollama",
                "generation",
                GenerationInput,
                GenerationOutput,
                generate,
            ),
        ]
    )
    clock = asyncio.get_running_loop().time()
    graph, _ = await compile_graph(
        GraphRequest(
            text="Which call sign?",
            document_id=document,
            verify_answer=True,
            retrieval_output_tokens=48,
            max_attempts=7,
            budget=RunBudgetV1(max_output_tokens=96),
        ),
        SimpleNamespace(registry=registry),
        uuid4(),
        clock,
    )
    state = SimpleNamespace(
        graph_store=SimpleNamespace(record=record, retrieve=retrieve),
        registry=registry,
        graph_jobs={},
        graph_lock=asyncio.Lock(),
        graph_executor=GraphExecutor(registry, asyncio.Lock()),
    )
    start_graph(state, graph, clock + 60)
    await state.graph_jobs[graph.id]
    assert invoked == ["embed", "generate"]
    assert [
        payload["reason"] for kind, payload in events if kind == "escalation.rejected"
    ] == ["remaining_budget"]
    assert events[-1][0] == "graph.abstained"
    assert events[-1][1]["verification"]["decision"]["reliability"] is None
