from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=768)
]


class GenerationInput(Contract):
    text: Text
    condition: Literal["natural", "request_unload"] = "natural"


class GenerationOutput(Contract):
    answer: str
    stop_reason: str | None


class EmbeddingInput(Contract):
    texts: list[Text] = Field(min_length=1, max_length=8)


class EmbeddingOutput(Contract):
    dimensions: Literal[384] = 384
    vectors: list[list[float]]


class SymbolicInput(Contract):
    operation: Literal["arithmetic", "simplify", "solve", "differentiate", "integrate"]
    expression: Annotated[str, StringConstraints(min_length=1, max_length=160)]


class SymbolicOutput(Contract):
    result: str | list[str]


ComponentId = Literal["qwen-fast", "qwen-strong", "minilm", "symbolic"]
ErrorCode = Literal[
    "deadline",
    "cancelled",
    "unavailable",
    "provider_busy",
    "provider_error",
    "invalid_output",
    "invalid_expression",
    "resource_limit",
    "route_infeasible",
    "internal_error",
]


class RunBudgetV1(Contract):
    deadline_seconds: float = Field(90, ge=0.1, le=120)
    max_output_tokens: int = Field(256, ge=1, le=256)


class GraphBudgetV1(RunBudgetV1):
    """Aggregate graph allowance across initial generation and one revision."""

    max_output_tokens: int = Field(256, ge=1, le=512)


class RunRequestV1(Contract):
    component: ComponentId
    input: dict[str, object]
    budget: RunBudgetV1 = Field(default_factory=RunBudgetV1)


class Timing(Contract):
    started_at: datetime
    finished_at: datetime
    wall_ms: float
    queue_ms: float | None = None
    database_start_ms: float | None = None
    model: str | None = None
    model_digest: str | None = None
    provider_request_dispatched: bool | None = None
    ollama_total_ns: int | None = None
    load_ns: int | None = None
    prefill_ns: int | None = None
    generation_ns: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    generation_tokens_per_second: float | None = None
    resident_before: list[str] | None = None
    resident_after: list[str] | None = None
    unload_acknowledged: bool | None = None
    missing_reason: str | None = None
    timeout_count: int = 0
    retry_count: int = 0


AttemptStatus = Literal["completed", "failed", "cancelled"]


class Attempt(Contract):
    status: AttemptStatus
    error_code: ErrorCode | None = None
    timing: Timing


class NodeResultV1(Contract):
    output: GenerationOutput | EmbeddingOutput | SymbolicOutput | None = None
    attempts: list[Attempt] = Field(min_length=1)


RunStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


class RunAcceptedV1(Contract):
    run_id: UUID
    status: RunStatus


class RunSnapshotV1(Contract):
    id: UUID
    component_id: ComponentId
    component_version: str
    configuration_digest: str
    prompt_version: str | None
    status: RunStatus
    result: GenerationOutput | EmbeddingOutput | SymbolicOutput | None
    error_code: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    run_wall_ms: float | None
    verification_status: Literal["unverified"] = "unverified"
    answer_confidence: None = None
    route_confidence: None = None


class AttemptSnapshotV1(Contract):
    run_id: UUID
    attempt_number: int
    status: AttemptStatus
    error_code: ErrorCode | None
    telemetry: Timing


class TelemetryV1(Contract):
    run_id: UUID
    attempts: list[AttemptSnapshotV1]
