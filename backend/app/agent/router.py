"""Capability-aware routing engine integrating Phase 2B/2C trained ML estimators."""

from typing import Any

from backend.app.agent.contracts import (
    AgentTurnRequest,
    BudgetAllocation,
    CandidateEvaluation,
    ComplexityAssessment,
    RoutingSummary,
)
from backend.app.providers.contracts import Modality, RegisteredModel
from backend.app.providers.registry import ModelProviderRegistry
from backend.app.routing.service import Routing
from ml.evaluate.phase2c import infer_candidates
from ml.evaluate.phase2c_policy import ROUTES
from ml.evaluate.phase2c_policy import Request as PolicyRequest
from ml.train.phase2b_features import SCHEMA as FEATURE_SCHEMA


class BudgetAllocator:
    """Maps operating mode and complexity to hard bounded execution budgets."""

    def allocate(
        self, request: AgentTurnRequest, assessment: ComplexityAssessment
    ) -> BudgetAllocation:
        if request.mode == "fast":
            return BudgetAllocation(
                mode="fast",
                max_wall_ms=30_000.0,
                max_output_tokens=512,
                max_model_calls=2,
                max_escalations=1,
                max_retrievals=1 if assessment.requires_retrieval else 0,
                max_tool_calls=3,
                max_graph_nodes=10,
            )
        if request.mode == "thorough":
            return BudgetAllocation(
                mode="thorough",
                max_wall_ms=90_000.0,
                max_output_tokens=2048,
                max_model_calls=4,
                max_escalations=2,
                max_retrievals=2 if assessment.requires_retrieval else 0,
                max_tool_calls=5,
                max_graph_nodes=14,
            )
        # Default: adaptive
        tokens = 1536 if assessment.complexity_level == "high" else 1024
        return BudgetAllocation(
            mode="adaptive",
            max_wall_ms=60_000.0,
            max_output_tokens=tokens,
            max_model_calls=3,
            max_escalations=2,
            max_retrievals=2 if assessment.requires_retrieval else 0,
            max_tool_calls=4,
            max_graph_nodes=12,
        )


class AgentRouter:
    """Combines trained Phase 2B/2C estimators with live capability/health routing."""

    def __init__(
        self, routing_service: Routing, provider_registry: ModelProviderRegistry
    ) -> None:
        self.routing_service = routing_service
        self.provider_registry = provider_registry

    def _run_trained_estimators(
        self, prompt: str
    ) -> tuple[bool, str | None, dict[str, dict[str, Any]]]:
        if self.routing_service.error is not None:
            return False, None, {}
        bounded = prompt.strip()[:768] or "query"
        try:
            policy_req = PolicyRequest(
                text=bounded,
                available=frozenset(ROUTES),
                max_output_tokens=256,
            )
            estimates = infer_candidates(
                policy_req,
                self.routing_service.classifier,
                None,
                self.routing_service.latency,
                self.routing_service.config.get("symbolic"),
                False,
                self.routing_service.status().artifacts,
            )
            serialized = {
                route: {
                    "correctness": est.correctness,
                    "latency_ms": est.latency,
                    "compute_proxy": est.compute,
                    "method": est.method,
                    "model_version": est.model_version,
                }
                for route, est in estimates.items()
            }
            return True, "phase2b-models-v1 / phase2c-v1", serialized
        except Exception:  # noqa: BLE001
            return False, None, {}

    def select_route(
        self,
        request: AgentTurnRequest,
        assessment: ComplexityAssessment,
        budget: BudgetAllocation,
    ) -> RoutingSummary:
        ml_ok, ml_ver, ml_estimates = self._run_trained_estimators(request.prompt)
        required_modality: Modality = "vision" if request.images else "text"
        all_models = self.provider_registry.list_models()

        target_tiers = (
            ("tier3_specialized", "tier2_strong", "tier1_fast")
            if required_modality == "vision"
            else ("tier1_fast", "tier2_strong")
            if request.routing_mode == "fixed_fast"
            else ("tier2_strong", "tier1_fast")
            if request.routing_mode == "fixed_strong"
            or assessment.recommended_tier == "tier2_strong"
            else ("tier1_fast", "tier2_strong")
        )

        candidates: list[CandidateEvaluation] = []
        eligible: list[tuple[int, float, RegisteredModel]] = []

        for model in all_models:
            if model.modalities == ("embedding",) or model.modalities == ("audio",):
                continue
            reasons: list[str] = []
            compatible = required_modality in model.modalities
            if not compatible:
                reasons.append(f"MISSING_MODALITY_{required_modality.upper()}")
            if request.routing_mode == "fixed_fast" and model.tier != "tier1_fast":
                reasons.append("EXCLUDED_BY_FIXED_FAST")
                compatible = False
            if request.routing_mode == "fixed_strong" and model.tier != "tier2_strong":
                reasons.append("EXCLUDED_BY_FIXED_STRONG")
                compatible = False

            health_state = self.provider_registry.health.circuit_state(
                model.provider, model.id
            )
            if not model.available:
                reasons.append(
                    "CIRCUIT_OPEN" if health_state == "open" else "PROVIDER_UNAVAILABLE"
                )
            lat = model.measured_latency_ms or model.estimated_latency_ms
            if lat > budget.max_wall_ms * 0.85:
                reasons.append("LATENCY_BUDGET_RISK")

            # Link Phase 2B/2C predictions honestly
            qwen_ref = ml_estimates.get(model.id)
            if model.id in {"qwen-fast", "qwen-strong"} and qwen_ref and ml_ok:
                pred_corr = qwen_ref.get("correctness")
                pred_scope = "trained_artifact_direct"
            elif ml_ok and "qwen-fast" in ml_estimates:
                pred_corr = None
                pred_scope = "original_qwen_reference_only"
            else:
                pred_corr = None
                pred_scope = "unavailable"

            if compatible and model.available:
                try:
                    tier_rank = target_tiers.index(model.tier)
                except ValueError:
                    tier_rank = 99
                # Prefer cloud providers over local Ollama if both are available in auto mode
                provider_rank = 0 if model.provider != "ollama" else 1
                # If learned mode requested and direct Qwen artifacts apply, honor ML score tiebreak
                if (
                    request.routing_mode == "learned"
                    and pred_scope == "trained_artifact_direct"
                    and pred_corr is not None
                ):
                    score_key = -pred_corr
                else:
                    score_key = lat
                eligible.append((tier_rank * 10 + provider_rank, score_key, model))

            candidates.append(
                CandidateEvaluation(
                    component_id=model.id,
                    model_name=model.model_name,
                    provider=model.provider,
                    tier=model.tier,
                    compatible=compatible,
                    available=model.available,
                    health_state=health_state,
                    predicted_correctness=pred_corr,
                    prediction_scope=pred_scope,
                    estimated_latency_ms=model.estimated_latency_ms,
                    measured_latency_ms=model.measured_latency_ms,
                    rejection_reasons=tuple(reasons),
                    selected=False,
                )
            )

        eligible.sort(key=lambda item: (item[0], item[1]))
        selected_model = eligible[0][2] if eligible else None
        fallback_chain = tuple(item[2].id for item in eligible[1:4])

        final_candidates: list[CandidateEvaluation] = []
        for cand in candidates:
            if selected_model and cand.component_id == selected_model.id:
                final_candidates.append(cand.model_copy(update={"selected": True}))
            else:
                final_candidates.append(cand)

        reason_codes: list[str] = []
        if ml_ok:
            reason_codes.append("TRAINED_ESTIMATOR_SCORED")
        if selected_model is None:
            reason_codes.append("NO_AVAILABLE_COMPATIBLE_MODEL")
            explanation = (
                f"No compatible, healthy inference provider is currently available for "
                f"modality '{required_modality}'."
            )
        else:
            if selected_model.provider != "ollama":
                reason_codes.append("CAPABILITY_CLOUD_ROUTING")
            else:
                reason_codes.append("LOCAL_OLLAMA_ROUTING")
            if assessment.recommended_tier == "tier2_strong":
                reason_codes.append("COMPLEXITY_ESCALATED_TO_STRONG_TIER")
            else:
                reason_codes.append("BALANCED_TIER1_SELECTION")
            explanation = (
                f"Selected {selected_model.id} ({selected_model.model_name} via {selected_model.provider}) "
                f"for {assessment.task_category} ({assessment.complexity_level} complexity) "
                f"under {request.mode} mode."
            )

        policy_label = (
            "learned-qwen-reference+capability"
            if request.routing_mode == "learned"
            else f"capability-{request.mode}"
        )
        return RoutingSummary(
            policy_used=policy_label,
            trained_estimator_participated=ml_ok,
            trained_estimator_version=ml_ver,
            feature_schema=FEATURE_SCHEMA,
            selected_component=selected_model.id if selected_model else None,
            selected_model=selected_model.model_name if selected_model else None,
            selected_provider=selected_model.provider if selected_model else None,
            selected_tier=selected_model.tier if selected_model else None,
            fallback_chain=fallback_chain,
            explanation=explanation,
            reason_codes=tuple(reason_codes),
            candidates=tuple(final_candidates),
            qwen_reference_estimates=ml_estimates,
        )
