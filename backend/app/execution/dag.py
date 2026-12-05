"""Versioned graph definitions and validation for the registered adapters."""

from datetime import datetime
from graphlib import CycleError, TopologicalSorter
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BeforeValidator, Field, StringConstraints

from backend.app.adapters.contracts import Registry
from backend.app.schemas import ComponentId, Contract, GraphBudgetV1, RunBudgetV1


def _accept_run_budget(value: object) -> object:
    return value.model_dump() if type(value) is RunBudgetV1 else value


GraphBudget = Annotated[GraphBudgetV1, BeforeValidator(_accept_run_budget)]


NodeId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,31}$")]
JsonField = Annotated[str, StringConstraints(pattern=r"^[A-Za-z_][A-Za-z0-9_-]{0,31}$")]
Operation = Literal[
    "adapter",
    "analysis",
    "arithmetic_prompt",
    "evidence_analysis",
    "evidence_select",
    "retrieve_more",
    "route",
    "format",
    "explain",
    "aggregate",
    "select",
    "retrieve",
    "cite",
]
Scalar = str | int | float | bool | None


class Binding(Contract):
    node: NodeId
    field: str


class Node(Contract):
    id: NodeId
    operation: Operation
    component: ComponentId | None = None
    version: Literal["1"] = "1"
    resource: Literal["internal", "ollama", "isolated_cpu", "database"] = "internal"
    inputs: dict[str, Binding] = Field(default_factory=dict)
    constants: dict[str, Scalar] = Field(default_factory=dict)
    dependencies: tuple[NodeId, ...] = ()
    output: tuple[str, ...]
    timeout_seconds: float = Field(120, gt=0, le=120)
    output_tokens: int = Field(0, ge=0, le=256)
    max_attempts: Literal[1] = 1
    failure_policy: Literal["skip_dependents"] = "skip_dependents"


class Graph(Contract):
    id: UUID
    run_id: UUID
    owner_id: UUID
    task_ref: str
    document_id: UUID | None = None
    schema_version: Literal["1"] = "1"
    compiler_version: Literal["1"] = "1"
    family: Literal["symbolic", "language", "assisted", "evidence", "parallel"]
    created_at: datetime
    revision: int = Field(0, ge=0, le=1)
    parent_revision: Literal[0] | None = None
    revision_reason: (
        Literal[
            "MANUAL_REPLACEMENT",
            "MANUAL_SYMBOLIC_BRANCH",
            "ARITHMETIC_CORRECTION",
            "LARGER_MODEL",
            "RETRIEVAL_ESCALATION",
        ]
        | None
    ) = None
    verify_answer: bool = False
    automatic_escalation: bool = True
    retrieval_output_tokens: int = Field(0, ge=0, le=255)
    escalation_output_tokens: int = Field(0, ge=0, le=255)
    required_json_fields: tuple[JsonField, ...] = Field((), max_length=8)
    verification_expression: str | None = Field(None, min_length=1, max_length=160)
    budget: GraphBudget
    max_attempts: int = Field(12, ge=1, le=12)
    cpu_slots: int = Field(2, ge=1, le=2)
    nodes: tuple[Node, ...] = Field(min_length=1, max_length=12)
    outputs: tuple[NodeId, ...] = Field(min_length=1, max_length=2)


# All accepted bindings are checked against these closed field contracts.
CONTRACTS = {
    "analysis": ({"text": "text"}, {"text": "text", "texts": "texts"}),
    "arithmetic_prompt": ({"expression": "text"}, {"text": "text"}),
    "evidence_analysis": (
        {"text": "text"},
        {"text": "text", "texts": "texts", "retry_texts": "texts"},
    ),
    "evidence_select": (
        {"evidence": "evidence", "question": "text"},
        {"text": "text", "evidence": "evidence"},
    ),
    "retrieve_more": (
        {"vectors": "vectors", "question": "text", "previous": "evidence"},
        {"text": "text", "evidence": "evidence"},
    ),
    "route": ({"text": "text"}, {"text": "text"}),
    "format": ({"value": "text", "exact": "symbolic"}, {"answer": "text"}),
    "explain": ({"value": "symbolic"}, {"text": "text"}),
    "aggregate": ({"left": "symbolic", "right": "symbolic"}, {"answer": "text"}),
    "select": (
        {"evidence": "evidence", "question": "text"},
        {"text": "text", "evidence": "evidence"},
    ),
    "retrieve": ({"vectors": "vectors"}, {"evidence": "evidence"}),
    "cite": (
        {"answer": "text", "evidence": "evidence"},
        {"answer": "text", "citations": "evidence"},
    ),
}
ADAPTERS = {
    "symbolic": ({"operation": "text", "expression": "text"}, {"result": "symbolic"}),
    "qwen-fast": ({"text": "text"}, {"answer": "text", "stop_reason": "optional_text"}),
    "qwen-strong": (
        {"text": "text"},
        {"answer": "text", "stop_reason": "optional_text"},
    ),
    "minilm": ({"texts": "texts"}, {"dimensions": "integer", "vectors": "vectors"}),
}


def validate(graph: Graph, registry: Registry) -> tuple[str, ...]:
    nodes = {node.id: node for node in graph.nodes}
    if len(nodes) != len(graph.nodes):
        raise ValueError("duplicate_node")
    if len(nodes) + int(graph.verify_answer) > graph.max_attempts:
        raise ValueError("attempt_budget")
    if (
        sum(node.output_tokens for node in nodes.values())
        + (
            (graph.escalation_output_tokens + graph.retrieval_output_tokens)
            if graph.revision == 0
            else 0
        )
        > graph.budget.max_output_tokens
    ):
        raise ValueError("token_budget")
    if bool(graph.revision) != (
        graph.parent_revision == 0 and graph.revision_reason is not None
    ):
        raise ValueError("invalid_revision")
    if graph.revision == 0 and (
        graph.parent_revision is not None or graph.revision_reason is not None
    ):
        raise ValueError("invalid_revision")
    outgoing = dict.fromkeys(nodes, 0)
    for node in nodes.values():
        if len(set(node.dependencies)) != len(node.dependencies):
            raise ValueError("duplicate_dependency")
        if not set(node.dependencies) <= nodes.keys():
            raise ValueError("unknown_dependency")
        for dependency in node.dependencies:
            outgoing[dependency] += 1
        if node.operation == "adapter":
            if node.component is None or node.component not in registry.components:
                raise ValueError("unknown_component")
            adapter = registry.get(node.component)
            if (adapter.version, adapter.resource) != (node.version, node.resource):
                raise ValueError("component_mismatch")
            if bool(node.output_tokens) != (
                node.component in ("qwen-fast", "qwen-strong")
            ):
                raise ValueError("invalid_node_tokens")
        else:
            resource = (
                "database"
                if node.operation in {"retrieve", "retrieve_more"}
                else "internal"
            )
            if (
                node.component is not None
                or node.resource != resource
                or node.output_tokens
            ):
                raise ValueError("invalid_internal_node")
        required, provided = signature(node)
        if set(node.output) != provided.keys() or len(node.output) != len(provided):
            raise ValueError("invalid_output_schema")
        if node.inputs.keys() & node.constants.keys():
            raise ValueError("duplicate_input")
        supplied = node.inputs.keys() | node.constants.keys()
        if node.operation == "format":
            valid = supplied in ({"value"}, {"exact"}, {"value", "exact"})
        else:
            valid = supplied == required.keys()
        if not valid:
            raise ValueError("invalid_inputs")
        for key, binding in node.inputs.items():
            if binding.node not in node.dependencies:
                raise ValueError("unbound_dependency")
            source = signature(nodes[binding.node])[1]
            if source.get(binding.field) != required[key]:
                raise ValueError("incompatible_binding")
        if any(
            required[key] != "text"
            or not isinstance(value, str)
            or not value.strip()
            or len(value) > 768
            for key, value in node.constants.items()
        ):
            raise ValueError("invalid_constant")
    if max(outgoing.values()) > 3:
        raise ValueError("fan_out")
    try:
        order = tuple(
            TopologicalSorter(
                {node.id: node.dependencies for node in graph.nodes}
            ).static_order()
        )
    except CycleError:
        raise ValueError("graph_cycle") from None
    depths: dict[str, int] = {}
    for node_id in order:
        depths[node_id] = 1 + max(
            (depths[item] for item in nodes[node_id].dependencies), default=0
        )
    if max(depths.values()) > 8:
        raise ValueError("depth_budget")
    if len(set(graph.outputs)) != len(graph.outputs) or any(
        item not in nodes or outgoing[item] or "answer" not in nodes[item].output
        for item in graph.outputs
    ):
        raise ValueError("invalid_graph_outputs")
    required_nodes = set(graph.outputs)
    for node_id in reversed(order):
        if node_id in required_nodes:
            required_nodes.update(nodes[node_id].dependencies)
    if required_nodes != nodes.keys():
        raise ValueError("disconnected_node")
    return order


def signature(node: Node) -> tuple[dict[str, str], dict[str, str]]:
    if node.operation != "adapter":
        return CONTRACTS[node.operation]
    if node.component is None:
        raise ValueError("unknown_component")
    return ADAPTERS[node.component]


def revisable_outputs(
    original: Graph, revised: Graph, completed: set[str], registry: Registry
) -> set[str]:
    """Return completed nodes whose definitions and ancestors survived a revision."""
    family_transition = (
        original.family == revised.family
        or (
            original.family == "symbolic"
            and revised.family == "parallel"
            and revised.revision_reason == "MANUAL_SYMBOLIC_BRANCH"
        )
        or (
            original.family == "language"
            and revised.family == "symbolic"
            and original.verify_answer
            and original.verification_expression is not None
            and revised.revision_reason == "ARITHMETIC_CORRECTION"
        )
    )
    old = {node.id: node for node in original.nodes}
    new = {node.id: node for node in revised.nodes}
    if (
        not family_transition
        or original.revision != 0
        or revised.revision != 1
        or revised.parent_revision != 0
        or revised.model_dump(
            exclude={
                "nodes",
                "family",
                "outputs",
                "revision",
                "parent_revision",
                "revision_reason",
            }
        )
        != original.model_dump(
            exclude={
                "nodes",
                "family",
                "outputs",
                "revision",
                "parent_revision",
                "revision_reason",
            }
        )
    ):
        raise ValueError("invalid_revision_parent")
    kept: set[str] = set()
    for node_id in validate(revised, registry):
        node = new[node_id]
        if (
            node_id in completed
            and old.get(node_id) == node
            and set(node.dependencies) <= kept
        ):
            kept.add(node_id)
    return kept
