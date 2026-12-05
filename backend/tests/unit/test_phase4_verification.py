from asyncio import get_running_loop
from hashlib import sha256
from uuid import uuid4

import pytest

from backend.app.adapters.contracts import Component, Registry
from backend.app.adapters.symbolic import Symbolic
from backend.app.execution.verification import (
    ArithmeticCheck,
    Citation,
    Evidence,
    Features,
    Status,
    decide,
    verify_arithmetic,
    verify_citations,
)
from backend.app.schemas import SymbolicInput, SymbolicOutput


@pytest.mark.parametrize(
    ("answer", "status"),
    [
        ("2/4", Status.VERIFIED),
        ("1/3", Status.CONTRADICTED),
        ("0)+(1/2", Status.UNSUPPORTED),
        ("x-x+1/2", Status.UNSUPPORTED),
        ("99051080/143", Status.CONTRADICTED),
    ],
)
@pytest.mark.asyncio
async def test_real_arithmetic_verification(answer, status):
    registry = Registry(
        [
            Component(
                "symbolic",
                "isolated_cpu",
                "bounded symbolic computation",
                SymbolicInput,
                SymbolicOutput,
                Symbolic().execute,
            )
        ]
    )
    finding = await verify_arithmetic(
        ArithmeticCheck(expression="1/2", answer=answer),
        registry,
        get_running_loop().time() + 10,
    )
    assert finding.status == status


def test_valid_provenance_does_not_establish_claim_support():
    chunk = Evidence(
        document_id=uuid4(),
        chunk_id=uuid4(),
        source="fixture",
        content="A candidate premise.",
        content_hash=sha256(b"A candidate premise.").hexdigest(),
    )
    citation = Citation.model_validate(chunk.model_dump(exclude={"content"}))
    assert verify_citations((), (chunk,), chunk.document_id).status == Status.INVALID
    assert verify_citations((citation,), (chunk,), uuid4()).status == Status.INVALID
    finding = verify_citations((citation,), (chunk,), chunk.document_id)
    assert finding.status == Status.INCONCLUSIVE
    features = Features(revision=0, findings=(finding,), route_success_estimate=0.99)
    decision = decide(features, completed=True, eligible_escalation=False)
    assert decision.action == "ABSTAIN"
    assert decision.reliability is None
    assert (
        decide(features, completed=True, eligible_escalation=True).action == "ESCALATE"
    )


@pytest.mark.asyncio
async def test_verification_checkpoints_and_preserves_original_attempt_budget():
    import asyncio
    from types import SimpleNamespace

    from backend.app.execution.graph_compiler import GraphRequest, compile_graph
    from backend.app.execution.graph_executor import GraphExecutor
    from backend.app.routing.submission import RoutingFailure

    registry = Registry(
        [
            Component(
                "symbolic",
                "isolated_cpu",
                "bounded symbolic computation",
                SymbolicInput,
                SymbolicOutput,
                Symbolic().execute,
            )
        ]
    )
    owner = uuid4()
    routing = SimpleNamespace(registry=registry)
    request = GraphRequest(
        text="Compute 4/8.",
        calculations=(SymbolicInput(operation="arithmetic", expression="4/8"),),
        verify_answer=True,
        max_attempts=4,
    )
    with pytest.raises(RoutingFailure, match="attempt_budget"):
        await compile_graph(
            request.model_copy(update={"max_attempts": 3}), routing, owner, 0
        )
    graph, _ = await compile_graph(request, routing, owner, 0)
    events = []

    async def record(kind, node, payload):
        events.append((kind, node, payload))

    async def retrieve(vector):
        raise AssertionError("arithmetic should not retrieve evidence")

    executor = GraphExecutor(registry, asyncio.Lock())
    deadline = get_running_loop().time() + 10
    result = await executor.execute(graph, deadline, record, retrieve)
    assert result["status"] == "completed"
    assert result["verification"]["decision"]["action"] == "ACCEPT"
    assert result["outputs"]["result"]["answer"] == "Exact result: 1/2"
    checkpoint = {
        node: data["output"] for kind, node, data in events if kind == "node.completed"
    }
    saved = next(data for kind, _, data in events if kind == "verification.completed")
    events.clear()
    replayed = await executor.execute(
        graph, deadline, record, retrieve, checkpoint, verification_checkpoint=saved
    )
    assert replayed["verification"] == result["verification"]
    assert [kind for kind, _, _ in events] == ["graph.started", "graph.completed"]
    interrupted = await executor.execute(
        graph, deadline, record, retrieve, checkpoint, verification_interrupted=True
    )
    assert interrupted["status"] == "abstained"
    assert interrupted["outputs"] == {}


@pytest.mark.asyncio
async def test_verified_exact_output_can_exceed_symbolic_input_literal_cap():
    symbolic = Symbolic()
    registry = Registry(
        [
            Component(
                "symbolic",
                "isolated_cpu",
                "arithmetic",
                SymbolicInput,
                SymbolicOutput,
                symbolic.execute,
            )
        ]
    )
    finding = await verify_arithmetic(
        ArithmeticCheck(expression="(9973*9931+9217)/(11*13)", answer="99051080/143"),
        registry,
        get_running_loop().time() + 10,
    )
    assert finding.status == Status.VERIFIED


@pytest.mark.parametrize(
    ("answer", "status", "reason"),
    [
        ('{"value": 42}', Status.INCONCLUSIVE, "structure_valid_semantics_unverified"),
        ('{"other": 42}', Status.INVALID, "missing_required_json_fields"),
        ('{"value": 1, "value": 2}', Status.INVALID, "invalid_json_object"),
        ('{"value": NaN}', Status.INVALID, "invalid_json_object"),
        ('{"value": 1e999}', Status.INVALID, "invalid_json_object"),
        ('[{"value": 42}]', Status.INVALID, "invalid_json_object"),
        ('{"value": 42,}', Status.INVALID, "invalid_json_object"),
    ],
)
def test_structured_contract_does_not_infer_semantic_correctness(
    answer, status, reason
):
    from backend.app.execution.verification import verify_structured

    result = verify_structured(answer, ("value",))
    assert result.status == status
    assert result.reason == reason


@pytest.mark.asyncio
async def test_quote_mismatch_is_invalid_before_nli():
    from backend.app.execution.verification import verify_evidence_answer

    chunk = Evidence(
        document_id=uuid4(),
        chunk_id=uuid4(),
        source="fixture",
        content="The server opens at 10 a.m.",
        content_hash=sha256(b"The server opens at 10 a.m.").hexdigest(),
    )
    finding = await verify_evidence_answer(
        '"The server closes at 7 p.m."', chunk, get_running_loop().time() + 1
    )
    assert finding.status == Status.INVALID
    assert finding.reason == "quotation_not_in_retrieved_excerpt"


@pytest.mark.asyncio
async def test_nli_worker_failure_is_unresolved(monkeypatch):
    from backend.app.execution.verification import verify_evidence_answer

    async def failed_worker(*args):
        raise OSError("fault injection")

    monkeypatch.setattr(
        "backend.app.execution.verification.check_in_worker", failed_worker
    )
    chunk = Evidence(
        document_id=uuid4(),
        chunk_id=uuid4(),
        source="fixture",
        content="A person eats an apple.",
        content_hash=sha256(b"A person eats an apple.").hexdigest(),
    )
    finding = await verify_evidence_answer(
        "Someone eats fruit.", chunk, get_running_loop().time() + 1
    )
    assert finding.status == Status.EXECUTION_FAILURE
    features = Features(revision=0, findings=(finding,))
    assert (
        decide(features, completed=True, eligible_escalation=False).action == "ABSTAIN"
    )


@pytest.mark.parametrize(
    ("answer", "normalized"),
    [
        ("The exact value is 8,000.", "8000"),
        ("**2/4**", "2/4"),
        (r"\(42\)", "42"),
        ("1 or 2", "1 or 2"),
        ("About 12", "About 12"),
        ("The answer is 12 kg.", "The answer is 12 kg."),
        ("1,00", "1,00"),
    ],
)
def test_whole_answer_presentation_normalization(answer, normalized):
    from backend.app.execution.verification import normalize_exact_answer

    assert normalize_exact_answer(answer) == normalized


@pytest.mark.asyncio
async def test_interrupted_arithmetic_verification_is_not_an_escalation_trigger(
    monkeypatch,
):
    import asyncio
    from types import SimpleNamespace

    from backend.app.execution.graph_compiler import GraphRequest, compile_graph
    from backend.app.execution.graph_executor import GraphExecutor
    from backend.app.schemas import GenerationInput, GenerationOutput

    async def no_dispatch(*args, **kwargs):
        raise AssertionError("interrupted verification must not dispatch or escalate")

    async def route(*args):
        return SimpleNamespace(
            decision=SimpleNamespace(selected="qwen-fast"), model_dump=lambda **_: {}
        )

    monkeypatch.setattr("backend.app.execution.graph_compiler.preview", route)
    registry = Registry(
        [
            Component(
                "qwen-fast",
                "ollama",
                "generation",
                GenerationInput,
                GenerationOutput,
                no_dispatch,
            ),
        ]
    )
    graph, _ = await compile_graph(
        GraphRequest(
            text="Compute 6*7.",
            verify_answer=True,
            generate_arithmetic_candidate=True,
            calculations=(SymbolicInput(operation="arithmetic", expression="6*7"),),
        ),
        SimpleNamespace(registry=registry),
        uuid4(),
        0,
    )
    checkpoint = {
        "analysis": {"text": "fixture"},
        "prompt": {"text": "fixture"},
        "generate": {"answer": "42", "stop_reason": "stop"},
        "result": {"answer": "42"},
    }
    events = []

    async def record(kind, node, data):
        events.append((kind, data))

    executor = GraphExecutor(registry, asyncio.Lock())
    deadline = get_running_loop().time() + 10
    initial = await executor.execute(
        graph,
        deadline,
        record,
        no_dispatch,
        checkpoint,
        verification_interrupted=True,
        escalate=no_dispatch,
    )
    saved = next(data for kind, data in events if kind == "verification.completed")
    replay = await executor.execute(
        graph,
        deadline,
        record,
        no_dispatch,
        checkpoint,
        verification_checkpoint=saved,
        escalate=no_dispatch,
    )
    assert initial["status"] == replay["status"] == "abstained"
    assert sum(kind == "verification.completed" for kind, _ in events) == 1


@pytest.mark.asyncio
async def test_learned_graph_compile_checks_existing_authorization_before_dispatch():
    from types import SimpleNamespace
    from uuid import uuid4

    from backend.app.execution.graph_compiler import GraphRequest, compile_graph
    from backend.app.routing.submission import RoutingFailure
    from backend.app.schemas import SymbolicInput

    owner = uuid4()

    def deny(candidate, payload):
        assert candidate == owner and payload.mode == "learned"
        return False

    request = GraphRequest(
        text="Evaluate 6*7.",
        routing_mode="learned",
        calculations=(SymbolicInput(operation="arithmetic", expression="6*7"),),
    )
    with pytest.raises(RoutingFailure) as failure:
        await compile_graph(request, SimpleNamespace(allowed=deny), owner, 0)
    assert failure.value.status == 403


@pytest.mark.asyncio
async def test_learned_graph_reserves_tokens_without_lowering_predictor_cap(
    monkeypatch,
):
    from types import SimpleNamespace

    from pydantic import ValidationError

    from backend.app.api.graphs import larger_model_revision
    from backend.app.execution.dag import Graph, validate
    from backend.app.execution.graph_compiler import GraphRequest, compile_graph
    from backend.app.schemas import GenerationInput, GenerationOutput, RunBudgetV1

    async def no_dispatch(*args, **kwargs):
        raise AssertionError("Compilation must not dispatch")

    async def preview(routing, owner, request, started):
        assert request.mode == "learned"
        assert request.max_output_tokens == 256
        return SimpleNamespace(
            decision=SimpleNamespace(selected="qwen-fast"), model_dump=lambda **_: {}
        )

    monkeypatch.setattr("backend.app.execution.graph_compiler.preview", preview)
    registry = Registry(
        [
            Component(
                component,
                "ollama",
                "generation",
                GenerationInput,
                GenerationOutput,
                no_dispatch,
            )
            for component in ("qwen-fast", "qwen-strong")
        ]
    )
    with pytest.raises(ValidationError):
        RunBudgetV1(max_output_tokens=304)
    assert (
        GraphRequest(text="Example", budget=RunBudgetV1()).budget.max_output_tokens
        == 256
    )

    request = GraphRequest.model_validate(
        {
            "text": "Return JSON with a name.",
            "routing_mode": "learned",
            "verify_answer": True,
            "required_json_fields": ["name"],
            "escalation_output_tokens": 48,
            "budget": {"max_output_tokens": 304},
        }
    )
    graph, _ = await compile_graph(
        request, SimpleNamespace(registry=registry, allowed=lambda *_: True), uuid4(), 0
    )
    persisted = Graph.model_validate_json(graph.model_dump_json())
    initial = next(node for node in persisted.nodes if node.id == "generate")
    revised = larger_model_revision(persisted)
    validate(revised, registry)
    retry = next(node for node in revised.nodes if node.id == "generate")
    assert (initial.output_tokens, retry.output_tokens) == (256, 48)
    assert retry.component == "qwen-strong"
    assert revised.budget == persisted.budget
