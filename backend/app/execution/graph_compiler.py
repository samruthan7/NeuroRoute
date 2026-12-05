"""Deterministic task-conditioned compiler for the allowlisted graph families."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field

from backend.app.execution.dag import (
    ADAPTERS,
    CONTRACTS,
    Binding,
    Graph,
    GraphBudget,
    JsonField,
    Node,
    Operation,
    validate,
)
from backend.app.execution.runs import digest
from backend.app.execution.verification import numeric_operand
from backend.app.routing.contracts import RoutingRequest
from backend.app.routing.service import Routing
from backend.app.routing.submission import RoutingFailure, preview
from backend.app.schemas import (
    ComponentId,
    Contract,
    GraphBudgetV1,
    SymbolicInput,
    Text,
)


class GraphRequest(Contract):
    text: Text
    calculations: tuple[SymbolicInput, ...] = Field((), max_length=2)
    explain: bool = False
    document_id: UUID | None = None
    budget: GraphBudget = Field(default_factory=GraphBudgetV1)
    verify_answer: bool = False
    routing_mode: Literal["capability", "learned", "fixed-strong"] = "capability"
    automatic_escalation: bool = True
    use_residency: bool = True
    retrieval_output_tokens: int = Field(0, ge=0, le=255)
    escalation_output_tokens: int = Field(0, ge=0, le=255)
    required_json_fields: tuple[JsonField, ...] = Field((), max_length=8)
    generate_arithmetic_candidate: bool = False
    max_attempts: int = Field(12, ge=1, le=12)

    def fingerprint(self) -> str:
        excluded = set()
        if self.routing_mode == "capability":
            excluded.add("routing_mode")
        if self.automatic_escalation:
            excluded.add("automatic_escalation")
        if self.use_residency:
            excluded.add("use_residency")
        if not self.verify_answer:
            excluded.add("verify_answer")
        if not self.generate_arithmetic_candidate:
            excluded.add("generate_arithmetic_candidate")
        if not self.escalation_output_tokens:
            excluded.add("escalation_output_tokens")
        if not self.retrieval_output_tokens:
            excluded.add("retrieval_output_tokens")
        if not self.required_json_fields:
            excluded.add("required_json_fields")
        return digest(self.model_dump(mode="json", exclude=excluded))


async def compile_graph(
    request: GraphRequest, routing: Routing, owner: UUID, started: float
) -> tuple[Graph, dict]:
    if (
        request.routing_mode != "capability"
        or not request.automatic_escalation
        or not request.use_residency
    ) and not routing.allowed(owner, RoutingRequest(text=request.text, mode="learned")):
        raise RoutingFailure(403, "experimental_policy_forbidden")
    if (request.document_id and request.calculations) or (
        request.explain and len(request.calculations) != 1
    ):
        raise RoutingFailure(422, "unsupported_task_combination")
    if request.required_json_fields and (
        not request.verify_answer
        or request.calculations
        or request.document_id
        or len(set(request.required_json_fields)) != len(request.required_json_fields)
    ):
        raise RoutingFailure(422, "invalid_structured_verification_request")
    reserve = request.escalation_output_tokens
    if reserve and (
        not request.required_json_fields
        or reserve >= request.budget.max_output_tokens
        or request.routing_mode == "fixed-strong"
    ):
        raise RoutingFailure(422, "invalid_larger_model_reservation")
    retrieval_reserve = request.retrieval_output_tokens
    if retrieval_reserve and (
        not request.verify_answer
        or request.document_id is None
        or reserve
        or retrieval_reserve >= request.budget.max_output_tokens
    ):
        raise RoutingFailure(422, "invalid_retrieval_reservation")
    initial_tokens = min(
        256, request.budget.max_output_tokens - reserve - retrieval_reserve
    )
    speculative = request.generate_arithmetic_candidate
    if speculative and (
        not request.verify_answer
        or request.explain
        or len(request.calculations) != 1
        or request.calculations[0].operation != "arithmetic"
        or not numeric_operand(request.calculations[0].expression)
    ):
        raise RoutingFailure(422, "invalid_arithmetic_candidate_request")
    verification_expression = (
        request.calculations[0].expression if speculative else None
    )
    nodes: list[Node] = []
    route = None

    def add(
        node_id: str,
        operation: Operation,
        *,
        component: ComponentId | None = None,
        constants: dict | None = None,
        dependencies: tuple[str, ...] = (),
        **inputs: tuple[str, str],
    ) -> None:
        entry = routing.registry.get(component) if component else None
        output = ADAPTERS[component][1] if component else CONTRACTS[operation][1]
        nodes.append(
            Node(
                id=node_id,
                operation=operation,
                component=component,
                resource=entry.resource
                if entry
                else ("database" if operation == "retrieve" else "internal"),
                output=tuple(output),
                constants=constants or {},
                dependencies=tuple(
                    dict.fromkeys(
                        (*dependencies, *(node for node, _ in inputs.values()))
                    )
                ),
                inputs={
                    key: Binding(node=node, field=field)
                    for key, (node, field) in inputs.items()
                },
                output_tokens=initial_tokens
                if component in ("qwen-fast", "qwen-strong")
                else 0,
            )
        )

    add(
        "analysis",
        "evidence_analysis" if retrieval_reserve else "analysis",
        constants={"text": request.text},
    )
    for index, calculation in enumerate(() if speculative else request.calculations, 1):
        add(
            f"calculate-{index}",
            "adapter",
            component="symbolic",
            constants=calculation.model_dump(),
            dependencies=("analysis",),
        )

    if len(request.calculations) == 2:
        family = "parallel"
        add(
            "result",
            "aggregate",
            left=("calculate-1", "result"),
            right=("calculate-2", "result"),
        )
    elif request.calculations and not request.explain and not speculative:
        family = "symbolic"
        add("result", "format", exact=("calculate-1", "result"))
    else:
        route = await preview(
            routing,
            owner,
            RoutingRequest(
                text=request.text,
                mode=request.routing_mode,
                max_latency_ms=request.budget.deadline_seconds * 1000,
                max_output_tokens=initial_tokens,
                allowed_routes=frozenset(("qwen-fast",))
                if reserve
                else frozenset(("qwen-fast", "qwen-strong")),
            ),
            started,
            **({} if request.use_residency else {"use_residency": False}),
        )
        component = route.decision.selected
        if component not in ("qwen-fast", "qwen-strong"):
            raise RoutingFailure(422, "graph_route_infeasible")
        if request.explain:
            family = "assisted"
            add("prompt", "explain", value=("calculate-1", "result"))
        elif request.document_id:
            family = "evidence"
            add("embed", "adapter", component="minilm", texts=("analysis", "texts"))
            add("retrieve", "retrieve", vectors=("embed", "vectors"))
            add(
                "prompt",
                "evidence_select" if retrieval_reserve else "select",
                evidence=("retrieve", "evidence"),
                question=("analysis", "text"),
            )
        else:
            family = "language"
            if verification_expression is not None:
                add(
                    "prompt",
                    "arithmetic_prompt",
                    constants={"expression": verification_expression},
                    dependencies=("analysis",),
                )
            else:
                add("prompt", "route", text=("analysis", "text"))
        add("generate", "adapter", component=component, text=("prompt", "text"))
        if family == "evidence":
            add(
                "result",
                "cite",
                answer=("generate", "answer"),
                evidence=("prompt", "evidence"),
            )
        elif family == "assisted":
            add(
                "result",
                "format",
                value=("generate", "answer"),
                exact=("calculate-1", "result"),
            )
        else:
            add("result", "format", value=("generate", "answer"))

    graph_id = uuid4()
    graph = Graph(
        id=graph_id,
        run_id=graph_id,
        owner_id=owner,
        task_ref=request.fingerprint(),
        verify_answer=request.verify_answer,
        automatic_escalation=request.automatic_escalation,
        escalation_output_tokens=reserve,
        retrieval_output_tokens=retrieval_reserve,
        required_json_fields=request.required_json_fields,
        verification_expression=verification_expression,
        family=family,
        document_id=request.document_id,
        created_at=datetime.now(UTC),
        budget=request.budget,
        max_attempts=request.max_attempts,
        nodes=tuple(nodes),
        outputs=("result",),
    )
    try:
        validate(graph, routing.registry)
    except ValueError as exc:
        raise RoutingFailure(422, str(exc)) from None
    return graph, route.model_dump(mode="json") if route else {}
