"""Typed contracts for the NeuroRoute conversational orchestration agent."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from backend.app.providers.contracts import (
    AudioAttachment,
    ImageAttachment,
    Modality,
    ModelTier,
    TaskCategory,
)
from backend.app.schemas import Contract

OperatingMode = Literal["fast", "adaptive", "thorough"]
RoutingPreference = Literal[
    "adaptive", "capability", "learned", "fixed_fast", "fixed_strong"
]
ComplexityLevel = Literal["low", "medium", "high"]
VerificationStatus = Literal[
    "exact_verified",
    "evidence_supported",
    "verification_inconclusive",
    "verification_failed",
    "not_independently_verified",
    "insufficient_evidence",
]
TerminationReason = Literal[
    "completed_verified",
    "completed_unverified",
    "preview_only",
    "budget_tokens_exhausted",
    "latency_deadline_reached",
    "escalation_limit_reached",
    "capability_unavailable",
    "user_cancelled",
    "insufficient_evidence_abstained",
    "execution_error",
]


class ConversationTurn(Contract):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=16_000)


class AgentTurnRequest(Contract):
    conversation_id: UUID | None = None
    prompt: str = Field(min_length=1, max_length=12_000)
    mode: OperatingMode = "adaptive"
    routing_mode: RoutingPreference = "adaptive"
    preview_only: bool = False
    document_ids: tuple[UUID, ...] = Field((), max_length=5)
    images: tuple[ImageAttachment, ...] = Field((), max_length=3)
    audio: AudioAttachment | None = None
    structured_fields: tuple[str, ...] = Field((), max_length=8)
    history: tuple[ConversationTurn, ...] = Field((), max_length=16)


class DetectedToolCall(Contract):
    tool_id: str
    payload: dict[str, Any]
    reason: str


class ComplexityAssessment(Contract):
    assessment_method: Literal["heuristic_plus_structural"] = (
        "heuristic_plus_structural"
    )
    task_category: TaskCategory
    complexity_level: ComplexityLevel
    modalities: tuple[Modality, ...]
    required_capabilities: tuple[str, ...]
    estimated_input_tokens: int
    estimated_subtasks: int
    requires_retrieval: bool
    requires_verification: bool
    math_indicators: int
    code_indicators: int
    reasoning_indicators: int
    ambiguity_detected: bool
    missing_data_detected: bool = False
    missing_data_reason: str | None = None
    lexical_features: dict[str, str | int | float | None] = Field(default_factory=dict)
    recommended_tier: ModelTier
    recommended_strategy: str
    detected_tools: tuple[DetectedToolCall, ...] = ()


class BudgetAllocation(Contract):
    mode: OperatingMode
    max_wall_ms: float
    max_output_tokens: int
    max_model_calls: int
    max_escalations: int
    max_retrievals: int
    max_tool_calls: int
    max_graph_nodes: int
    consumed_wall_ms: float = 0.0
    consumed_output_tokens: int = 0
    consumed_input_tokens: int = 0
    consumed_model_calls: int = 0
    consumed_escalations: int = 0
    consumed_retrievals: int = 0
    consumed_tool_calls: int = 0


class CandidateEvaluation(Contract):
    component_id: str
    model_name: str | None = None
    provider: str
    tier: str
    compatible: bool
    available: bool
    health_state: str = "closed"
    predicted_correctness: float | None = None
    prediction_scope: Literal[
        "trained_artifact_direct", "original_qwen_reference_only", "unavailable"
    ] = "unavailable"
    estimated_latency_ms: float | None = None
    measured_latency_ms: float | None = None
    rejection_reasons: tuple[str, ...] = ()
    selected: bool = False


class RoutingSummary(Contract):
    policy_used: str
    trained_estimator_participated: bool
    trained_estimator_version: str | None = None
    feature_schema: str
    selected_component: str | None = None
    selected_model: str | None = None
    selected_provider: str | None = None
    selected_tier: str | None = None
    fallback_chain: tuple[str, ...] = ()
    explanation: str
    reason_codes: tuple[str, ...] = ()
    candidates: tuple[CandidateEvaluation, ...] = ()
    qwen_reference_estimates: dict[str, dict[str, Any]] = Field(default_factory=dict)


class AgentNodeSpec(Contract):
    id: str
    label: str
    node_type: Literal[
        "input",
        "router",
        "audio",
        "vision",
        "embedding",
        "retrieval",
        "tool",
        "model",
        "verification",
        "escalation",
        "synthesis",
    ]
    component: str
    status: Literal[
        "pending", "queued", "running", "completed", "failed", "skipped"
    ] = "pending"
    revision: int = 0
    dependencies: tuple[str, ...] = ()
    started_at: datetime | None = None
    finished_at: datetime | None = None
    wall_ms: float | None = None
    input_summary: str | None = None
    output_summary: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    error_detail: str | None = None


class AgentEdgeSpec(Contract):
    source: str
    target: str
    conditional: bool = False
    label: str | None = None


class AgentExecutionGraph(Contract):
    execution_id: UUID
    revision: int = 0
    parallel_branches: bool = False
    nodes: tuple[AgentNodeSpec, ...]
    edges: tuple[AgentEdgeSpec, ...]


class EscalationRecord(Contract):
    revision: int
    trigger: str
    from_component: str
    to_component: str
    action: str
    remaining_budget_ms: float
    outcome: str


class VerificationFindingRecord(Contract):
    verifier: str
    status: str
    reason: str
    wall_ms: float
    details: dict[str, Any] = Field(default_factory=dict)


class VerificationSummary(Contract):
    status: VerificationStatus
    route_success_estimate: float | None = None
    route_estimate_scope: str = "unavailable"
    evidence_sufficiency: Literal[
        "sufficient", "partial", "insufficient", "not_applicable"
    ] = "not_applicable"
    calibrated_answer_confidence: None = None
    explanation: str = ""
    findings: tuple[VerificationFindingRecord, ...] = ()
    wall_ms: float = 0.0


class RetrievedCitation(Contract):
    document_id: UUID
    chunk_id: UUID
    source: str
    excerpt: str
    similarity: float | None = None
    retrieval_method: Literal["pgvector_cosine", "lexical_fallback"] = "pgvector_cosine"


class ExecutionTelemetry(Contract):
    models_used: tuple[str, ...] = ()
    tools_used: tuple[str, ...] = ()
    routing_policy: str
    verification_status: VerificationStatus
    escalation_count: int = 0
    total_wall_ms: float = 0.0
    ttft_ms: float | None = None
    load_ms: float | None = None
    generation_ms: float | None = None
    retrieval_ms: float | None = None
    verification_ms: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    strong_model_calls: int = 0
    neurons_reserved: int = 0
    neurons_actual: int | None = None
    neurons_estimated: int = 0
    cost_usd: float | None = None
    cost_estimated: bool = False
    termination_reason: TerminationReason


class AgentEvent(Contract):
    execution_id: UUID
    sequence: int
    kind: str
    timestamp: datetime
    node_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
