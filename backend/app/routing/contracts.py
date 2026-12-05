from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from backend.app.schemas import Contract, SymbolicInput, Text
from ml.evaluate.phase2c_policy import ROUTES, RouteId

Mode = Literal["fixed-fast", "fixed-strong", "capability", "learned", "shadow"]
Profile = Literal["accuracy-first", "balanced", "latency-first", "resource-efficient"]


class RoutingRequest(Contract):
    text: Text
    symbolic: SymbolicInput | None = None
    mode: Mode = "capability"
    profile: Profile = "balanced"
    max_latency_ms: float | None = Field(None, ge=100, le=120_000, strict=True)
    max_output_tokens: int = Field(256, ge=1, le=256, strict=True)
    max_compute: float | None = Field(None, ge=0, allow_inf_nan=False, strict=True)
    allowed_routes: frozenset[RouteId] = Field(frozenset(ROUTES), min_length=1)


class RuntimeState(Contract):
    captured_at: datetime
    residency_at: datetime | None
    residency: Literal["observed", "unknown", "stale"]
    resident_models: list[str] | None
    installed_routes: list[RouteId] | None
    installed_model_digests: dict[RouteId, str | None] = Field(default_factory=dict)
    available_routes: list[RouteId]
    ollama_available: bool
    dispatcher_reserved: bool
    execution_capacity: int
    queued_or_running: int
    queue_depth: int | None = None
    provider_queue_depth: int | None = None
    requested_compute_budget: float | None = None
    allowed_routes: tuple[RouteId, ...] = ()
    requested_latency_ms: float | None
    requested_output_tokens: int
    effective_output_tokens: int
    remaining_ms: float


class Candidate(Contract):
    raw: float | None
    calibrated: float | None
    correctness: float | None
    method: str
    latency: float | None
    latency_estimator: str
    budget_latency: float | None
    compute: float | None
    condition: str
    output_cap: int
    model_version: str
    eligible: bool
    grammar_eligible: bool | None
    operation_supported: bool
    budget_feasible: bool
    utility: float | None
    reason_codes: list[str]
    switch_required: bool | None
    pareto: bool


class PolicyDecision(Contract):
    version: str
    explanation: str
    weights: dict[str, float]
    candidates: dict[RouteId, Candidate]
    selected: RouteId | None
    pareto: tuple[RouteId, ...]
    observed_residency: tuple[str, ...] | None
    status: Literal["selected", "abstained"]
    selection_utility_margin: float | None
    reason_codes: list[str]


class RoutingDecision(Contract):
    version: Literal["phase2d-routing-v1"] = "phase2d-routing-v1"
    mode: Mode
    policy: Mode
    profile: Profile
    created_at: datetime
    feature_schema: str
    artifact_versions: dict[str, str]
    runtime: RuntimeState
    decision: PolicyDecision
    shadow: PolicyDecision | None = None
    agrees: bool | None = None
    shadow_error: str | None = None
    timings_ms: dict[str, float | None]


class RoutingHistory(Contract):
    run_id: UUID
    decisions: list[RoutingDecision]


class PolicyStatus(Contract):
    mode: Mode
    version: str
    available: bool
    authorized: bool
    default: bool = False


class ArtifactStatus(Contract):
    learned_available: bool
    reason: str | None
    artifacts: dict[str, str]
    feature_schema: str
