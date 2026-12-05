import asyncio
from time import perf_counter
from typing import Any
from uuid import UUID, uuid4

from backend.app.adapters.contracts import Component
from backend.app.adapters.ollama import PROMPT_VERSION
from backend.app.execution.runs import digest
from backend.app.routing.contracts import RoutingDecision, RoutingRequest
from backend.app.routing.service import Routing
from backend.app.schemas import Contract, GenerationInput, RunBudgetV1, RunRequestV1


class RoutingFailure(Exception):
    def __init__(self, status: int, code: str):
        self.status = status
        self.code = code


def deadline_for(request: RoutingRequest, start: float) -> float:
    return start + (request.max_latency_ms or 90_000) / 1000


async def preview(
    routing: Routing,
    owner: UUID,
    payload: RoutingRequest,
    started: float,
    *,
    use_residency: bool = True,
) -> RoutingDecision:
    if not routing.allowed(owner, payload):
        raise RoutingFailure(403, "experimental_policy_forbidden")
    if payload.mode == "learned" and routing.error is not None:
        raise RoutingFailure(503, "learned_policy_unavailable")
    try:
        async with asyncio.timeout_at(deadline_for(payload, started)):
            if use_residency:
                result = await routing.select(payload, deadline_for(payload, started))
            else:
                result = await routing.select(
                    payload, deadline_for(payload, started), use_residency=False
                )
            if asyncio.get_running_loop().time() >= deadline_for(payload, started):
                raise TimeoutError
            return result
    except TimeoutError:
        raise RoutingFailure(504, "deadline_exceeded") from None


async def submit(
    routing: Routing,
    owner: UUID,
    payload: RoutingRequest,
    started: float,
    key: str,
    request_id: str,
) -> dict[str, Any]:
    runs = routing.runs
    if not routing.allowed(owner, payload):
        raise RoutingFailure(403, "experimental_policy_forbidden")
    deadline = deadline_for(payload, started)
    fingerprint = digest(
        {
            "routing": payload.model_dump(mode="json", exclude={"allowed_routes"}),
            "allowed_routes": sorted(payload.allowed_routes),
        }
    )
    validation_ms = (asyncio.get_running_loop().time() - started) * 1000
    clock = perf_counter() - validation_ms / 1000
    try:
        async with asyncio.timeout_at(deadline):
            existing = await runs.database.find_run(owner, key)
            if existing is not None:
                if existing["request_fingerprint"] != fingerprint:
                    raise RoutingFailure(409, "idempotency_conflict")
                return {"run_id": existing["id"], "status": existing["status"]}
            decision = await preview(routing, owner, payload, started)
            chosen = decision.decision.selected
            if "CHALLENGER_PREDICTION_FAILED" in decision.decision.reason_codes:
                raise RoutingFailure(503, "prediction_failed")
            if chosen is None:
                raise RoutingFailure(422, decision.decision.reason_codes[-1].lower())
            component = routing.registry.get(chosen)
            value = (
                payload.symbolic
                if chosen == "symbolic"
                else GenerationInput(text=payload.text)
            )
            if value is None:
                raise RoutingFailure(422, "invalid_component_input")
            budget = RunBudgetV1(
                deadline_seconds=(payload.max_latency_ms or 90_000) / 1000,
                max_output_tokens=payload.max_output_tokens,
            )
            execution = RunRequestV1(
                component=chosen, input=value.model_dump(), budget=budget
            )
            decision.timings_ms["request_to_validation"] = validation_ms

            async def revalidate(
                limit: float,
            ) -> tuple[Component[Contract], Contract] | None:
                if component.resource != "ollama":
                    return component, value
                updated = await routing.select(payload, limit)
                revised = updated.decision.selected
                updated.decision.reason_codes.append("PRE_DISPATCH_REVALIDATION")
                target = routing.registry.get(revised) if revised is not None else None
                target_value = (
                    payload.symbolic
                    if revised == "symbolic"
                    else GenerationInput(text=payload.text)
                )
                metadata = None
                if target is not None and revised != chosen:
                    updated.decision.reason_codes.append("PRE_DISPATCH_ROUTE_CHANGED")
                    metadata = (
                        target.id,
                        target.version,
                        runs.configuration(target, budget.max_output_tokens),
                        PROMPT_VERSION if target.capability == "generation" else None,
                    )
                await runs.database.add_decision(
                    owner, row["id"], updated.model_dump(mode="json"), metadata
                )
                if target is None or target_value is None:
                    return None
                return target, target_value

            async with runs.lock:
                await runs.recover(owner)
                if runs.closing or len(runs.jobs) >= 8:
                    raise RoutingFailure(503, "dispatcher_busy")
                row, created = await runs.database.create_run(
                    owner,
                    uuid4(),
                    key,
                    fingerprint,
                    component.id,
                    component.version,
                    runs.configuration(component, budget.max_output_tokens),
                    PROMPT_VERSION if component.capability == "generation" else None,
                    budget.model_dump(mode="json"),
                    decision.model_dump(mode="json"),
                )
                if created:
                    job = asyncio.create_task(
                        runs.execute(
                            owner,
                            row["id"],
                            execution,
                            value,
                            component,
                            started,
                            clock,
                            request_id,
                            revalidate,
                        )
                    )
                    runs.jobs.add(job)
                    job.add_done_callback(runs.jobs.discard)
                elif row["request_fingerprint"] != fingerprint:
                    raise RoutingFailure(409, "idempotency_conflict")
            return {"run_id": row["id"], "status": row["status"]}
    except TimeoutError:
        raise RoutingFailure(504, "deadline_exceeded") from None
