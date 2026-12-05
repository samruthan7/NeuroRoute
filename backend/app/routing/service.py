import asyncio
from datetime import UTC, datetime
from time import perf_counter
from typing import Any
from uuid import UUID

import httpx

from backend.app.adapters.contracts import Registry
from backend.app.execution.runs import Runs
from backend.app.routing import artifacts
from backend.app.routing.contracts import (
    ArtifactStatus,
    PolicyDecision,
    RoutingDecision,
    RoutingRequest,
    RuntimeState,
)
from ml.evaluate.phase2c_policy import (
    PROFILES,
    ROUTES,
    Estimate,
    Request,
    compute_proxy,
    decide,
    features,
)
from ml.train.phase2b_features import SCHEMA as FEATURE_SCHEMA

VERSION = "phase2d-routing-v1"
OBSERVATION_MAX_AGE_SECONDS = 2
MODES = ("fixed-fast", "fixed-strong", "capability", "learned", "shadow")


class Routing:
    def __init__(
        self, runs: Runs, registry: Registry, experimental_owners: frozenset[UUID]
    ):
        self.runs = runs
        self.registry = registry
        self.experimental_owners = experimental_owners
        self.config: dict[str, Any] = {}
        self.classifier: Any = None
        self.latency: Any = None
        self.error: str | None = None
        try:
            self.config, self.classifier, self.latency = artifacts.load()
        except Exception as exc:  # noqa: BLE001 - trusted artifact load boundary
            # Exception messages from serialization or filesystem libraries can include paths.
            self.error = (
                str(exc)
                if isinstance(exc, ValueError)
                and str(exc)
                in {
                    "artifact_dependency_mismatch",
                    "artifact_policy_mismatch",
                    "artifact_model_mismatch",
                    "artifact_pipeline_mismatch",
                    "artifact_checksum_mismatch",
                    "artifact_provenance_mismatch",
                    "artifact_feature_schema_mismatch",
                }
                else "artifact_missing"
                if isinstance(exc, FileNotFoundError)
                else "artifact_load_failed"
            )

    def status(self) -> ArtifactStatus:
        return ArtifactStatus(
            learned_available=self.error is None,
            reason=self.error,
            artifacts=artifacts.MODELS if self.error is None else {},
            feature_schema=FEATURE_SCHEMA,
        )

    def allowed(self, owner: UUID, request: RoutingRequest) -> bool:
        return request.mode != "learned" or owner in self.experimental_owners

    async def observe(self, request: RoutingRequest, deadline: float) -> RuntimeState:
        ollama = self.runs.ollama
        installed = None
        resident = None
        resident_at = None
        model_digests = {}
        residency_started = None
        try:
            # Bound observation separately so a degraded provider leaves time for CPU routing.
            async with asyncio.timeout_at(
                min(deadline, asyncio.get_running_loop().time() + 2.1)
            ):
                models = await ollama.models()
                installed = [
                    route
                    for route in ROUTES
                    if self.registry.get(route).model in models
                ]
                model_digests = {
                    route: models.get(self.registry.get(route).model)
                    for route in installed
                }
                residency_started = asyncio.get_running_loop().time()
                observation_at = datetime.now(UTC)
                resident = await ollama.residency()
                if resident is not None:
                    resident_at = observation_at
        except (
            TimeoutError,
            httpx.HTTPError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ):
            pass
        now = datetime.now(UTC)
        stale = (
            resident_at is not None
            and residency_started is not None
            and asyncio.get_running_loop().time() - residency_started
            > OBSERVATION_MAX_AGE_SECONDS
        )
        reserved = ollama.marker.exists()
        draining = ollama.inflight is not None and not ollama.inflight.done()
        locked_out = reserved and not draining
        return RuntimeState(
            captured_at=now,
            residency_at=resident_at,
            residency="stale"
            if stale
            else "observed"
            if resident is not None
            else "unknown",
            resident_models=resident,
            installed_routes=installed,
            installed_model_digests=model_digests,
            available_routes=["symbolic", *(installed or [])]
            if not locked_out
            else ["symbolic"],
            ollama_available=installed is not None,
            dispatcher_reserved=reserved,
            execution_capacity=0
            if reserved or installed is None or self.runs.dispatch_lock.locked()
            else 1,
            queued_or_running=len(self.runs.jobs),
            queue_depth=self.runs.ollama_waiters,
            requested_compute_budget=request.max_compute,
            allowed_routes=tuple(sorted(request.allowed_routes)),
            requested_latency_ms=request.max_latency_ms,
            requested_output_tokens=request.max_output_tokens,
            effective_output_tokens=min(
                request.max_output_tokens, ollama.settings.ollama_num_predict
            ),
            remaining_ms=max(0, (deadline - asyncio.get_running_loop().time()) * 1000),
        )

    async def select(
        self, payload: RoutingRequest, deadline: float, *, use_residency: bool = True
    ) -> RoutingDecision:
        clock = perf_counter()
        state = await self.observe(payload, deadline)
        observed = perf_counter()
        allowed = payload.allowed_routes
        fixed = {"fixed-fast": "qwen-fast", "fixed-strong": "qwen-strong"}.get(
            payload.mode
        )
        if fixed:
            allowed = allowed.intersection({fixed})
        request = Request(
            text=payload.text,
            symbolic=payload.symbolic,
            available=frozenset(state.available_routes),
            allowed=allowed,
            resident_models=tuple(state.resident_models or ())
            if use_residency and state.residency == "observed"
            else None,
            max_latency_ms=max(0.001, state.remaining_ms)
            if payload.max_latency_ms is not None
            else None,
            max_output_tokens=state.effective_output_tokens,
            max_compute=payload.max_compute,
        )
        estimates = {}
        shadow_error = self.error
        timing: list[tuple[int, int]] = []
        prediction_timing: list[tuple[int | None, int | None]] = []
        if self.error is None:
            try:
                from ml.evaluate.phase2c import infer_candidates

                estimates = infer_candidates(
                    request,
                    self.classifier,
                    None,
                    self.latency,
                    self.config["symbolic"],
                    False,
                    artifacts.MODELS,
                    timing,
                    prediction_timing,
                )
            except Exception:  # noqa: BLE001 - isolate optional predictor failures
                shadow_error = "prediction_failed"
        if shadow_error is not None:
            estimates = {
                route: Estimate(
                    compute=compute_proxy(features(request, route)),
                    output_cap=request.max_output_tokens,
                )
                for route in request.allowed & request.available
                if route != "symbolic"
            }
            estimates["symbolic"] = Estimate(compute=0, output_cap=0)
        incompatible = set()
        configurations = self.config.get("training_configurations", {})
        for route, estimate in tuple(estimates.items()):
            if route == "symbolic" or route not in configurations:
                continue
            trained = configurations[route]
            if (
                state.installed_model_digests.get(route) != trained["model_digest"]
                or self.runs.configuration(self.registry.get(route), 256)
                != trained["config_digest"]
            ):
                incompatible.add(route)
                estimates[route] = Estimate(
                    compute=estimate.compute,
                    output_cap=estimate.output_cap,
                    condition=estimate.condition,
                )
        predicted = perf_counter()
        normalization = self.config.get("normalization", {})
        args = (
            request,
            estimates,
            PROFILES[payload.profile],
            normalization.get("latency_ms", 1),
            normalization.get("parameter_billion_tokens", 1),
        )
        champion = PolicyDecision.model_validate(
            decide(*args, capability_first=payload.mode != "learned")
        )
        if shadow_error is not None and payload.mode == "learned":
            champion.reason_codes.append("CHALLENGER_PREDICTION_FAILED")
        for route in incompatible:
            champion.candidates[route].reason_codes.append(
                "PREDICTOR_CONFIGURATION_MISMATCH"
            )
        if state.residency == "stale":
            champion.reason_codes.append("STALE_RESIDENCY")
        if not use_residency:
            champion.reason_codes.append("RESIDENCY_ABLATION")
        if not any(item.eligible for item in champion.candidates.values()):
            champion.reason_codes.append("NO_ELIGIBLE_ROUTE")
        optimized = perf_counter()
        shadow = None
        if payload.mode == "shadow" and shadow_error is None:
            try:
                shadow = PolicyDecision.model_validate(decide(*args))
                for route in incompatible:
                    shadow.candidates[route].reason_codes.append(
                        "PREDICTOR_CONFIGURATION_MISMATCH"
                    )
            except Exception:  # noqa: BLE001 - isolate optional predictor failures
                shadow_error = "shadow_policy_failed"
        ended = perf_counter()
        correctness_times = [
            value for value, _ in prediction_timing if value is not None
        ]
        latency_times = [value for _, value in prediction_timing if value is not None]
        return RoutingDecision(
            mode=payload.mode,
            policy="capability" if payload.mode == "shadow" else payload.mode,
            profile=payload.profile,
            created_at=datetime.now(UTC),
            feature_schema=FEATURE_SCHEMA,
            artifact_versions=self.status().artifacts,
            runtime=state,
            decision=champion,
            shadow=shadow,
            agrees=champion.selected == shadow.selected if shadow is not None else None,
            shadow_error=shadow_error if payload.mode == "shadow" else None,
            timings_ms={
                "runtime_state": (observed - clock) * 1000,
                "feature_extraction": sum(a for a, _ in timing) / 1e6
                if timing
                else None,
                "candidate_prediction": sum(b for _, b in timing) / 1e6
                if timing
                else None,
                "correctness_prediction": sum(correctness_times) / 1e6
                if correctness_times
                else None,
                "latency_prediction": sum(latency_times) / 1e6
                if latency_times
                else None,
                "policy": (optimized - predicted) * 1000,
                "shadow_policy": (ended - optimized) * 1000
                if payload.mode == "shadow"
                else None,
                "routing_wall": (ended - clock) * 1000,
            },
        )
