import asyncio
from time import perf_counter
from typing import Annotated, Any
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from psycopg import Error as DatabaseError
from pydantic import ValidationError

from backend.app.adapters.contracts import Registry
from backend.app.adapters.ollama import PROMPT_VERSION
from backend.app.api.host_resources import HostResources
from backend.app.auth.bearer import principal
from backend.app.execution import nli
from backend.app.execution.runs import Runs, digest
from backend.app.persistence.database import Database
from backend.app.routing.contracts import (
    ArtifactStatus,
    PolicyStatus,
    RoutingDecision,
    RoutingHistory,
    RoutingRequest,
)
from backend.app.routing.service import MODES, VERSION, Routing
from backend.app.routing.submission import (
    RoutingFailure,
    preview,
)
from backend.app.routing.submission import (
    submit as submit_routed,
)
from backend.app.schemas import RunAcceptedV1, RunRequestV1, RunSnapshotV1, TelemetryV1

health = APIRouter()
router = APIRouter()
Owner = Annotated[UUID, Depends(principal)]


@router.get("/system/resources", response_model=HostResources)
async def host_resources(request: Request, owner: Owner) -> HostResources:
    return await request.app.state.host_resources.read()


@router.get("/system/nli", response_model=nli.NliReadiness)
async def nli_readiness(owner: Owner) -> nli.NliReadiness:
    return nli.readiness()


@health.get("/healthz")
async def liveness() -> dict[str, str]:
    return {"status": "alive"}


@health.get("/readyz")
async def readiness(request: Request) -> JSONResponse:
    runs: Runs = request.app.state.runs
    ollama = runs.ollama
    provider_registry = getattr(request.app.state, "provider_registry", None)

    async def database_ready() -> bool:
        try:
            async with asyncio.timeout(5):
                return await runs.database.ready()
        except (TimeoutError, DatabaseError, OSError):
            return False

    async def models_ready() -> bool:
        try:
            models = await ollama.models()
            settings = ollama.settings
            return {
                settings.ollama_fast_model,
                settings.ollama_strong_model,
                settings.ollama_embedding_model,
            }.issubset(models)
        except (
            httpx.HTTPError,
            ValueError,
            TimeoutError,
            TypeError,
            KeyError,
            AttributeError,
        ):
            return False

    db, model = await asyncio.gather(database_ready(), models_ready())
    cloud_ready = (
        provider_registry.has_any_cloud_provider()
        if provider_registry is not None
        else False
    )
    dispatcher = not ollama.marker.exists() or bool(
        ollama.inflight is not None and not ollama.inflight.done()
    )
    ready = db and (cloud_ready or (model and dispatcher)) and not runs.closing
    return JSONResponse(
        {
            "status": "ready" if ready else "unready",
            "database": db,
            "ollama_models": model,
            "cloud_providers": cloud_ready,
            "dispatcher": dispatcher,
        },
        status_code=200 if ready else 503,
    )


@router.get("/components")
async def components(request: Request, owner: Owner) -> dict[str, Any]:
    registry: Registry = request.app.state.registry
    runs: Runs = request.app.state.runs
    try:
        models = await runs.ollama.models()
    except (
        httpx.HTTPError,
        ValueError,
        TimeoutError,
        TypeError,
        KeyError,
        AttributeError,
    ):
        models = {}
    return {
        "components": [
            item.describe()
            | {
                "config_digest": runs.configuration(item, 256),
                "model_digest": models.get(item.model) if item.model else None,
            }
            for item in registry.components.values()
        ],
    }


@router.post("/runs", status_code=202, response_model=RunAcceptedV1)
async def submit(
    payload: RunRequestV1 | RoutingRequest,
    request: Request,
    owner: Owner,
    idempotency_key: Annotated[
        str, Header(min_length=1, max_length=128, pattern=r"^[!-~]+$")
    ],
) -> dict[str, Any]:
    if isinstance(payload, RoutingRequest):
        try:
            return await submit_routed(
                request.app.state.routing,
                owner,
                payload,
                request.state.request_started,
                idempotency_key,
                request.state.request_id,
            )
        except RoutingFailure as exc:
            raise HTTPException(exc.status, exc.code) from None
    accepted, clock = asyncio.get_running_loop().time(), perf_counter()
    runs: Runs = request.app.state.runs
    registry: Registry = request.app.state.registry
    component = registry.get(payload.component)
    try:
        value = component.input_schema.model_validate(payload.input)
    except ValidationError:
        raise HTTPException(422, "invalid_component_input") from None
    key = idempotency_key
    config = runs.configuration(component, payload.budget.max_output_tokens)
    fingerprint = digest(
        {
            "component": payload.component,
            "input": value.model_dump(mode="json"),
            "budget": payload.budget.model_dump(mode="json"),
            "config": config,
        }
    )
    async with runs.lock:
        await runs.recover(owner)
        if runs.closing or len(runs.jobs) >= 8:
            raise HTTPException(503, "dispatcher_busy", headers={"Retry-After": "1"})
        row, created = await runs.database.create_run(
            owner,
            uuid4(),
            key,
            fingerprint,
            component.id,
            component.version,
            config,
            PROMPT_VERSION if component.capability == "generation" else None,
            payload.budget.model_dump(mode="json"),
        )
        if created:
            job = asyncio.create_task(
                runs.execute(
                    owner,
                    row["id"],
                    payload,
                    value,
                    component,
                    accepted,
                    clock,
                    request.state.request_id,
                )
            )
            runs.jobs.add(job)
            job.add_done_callback(runs.jobs.discard)
        elif row["request_fingerprint"] != fingerprint:
            raise HTTPException(409, "idempotency_conflict")
    return {"run_id": row["id"], "status": row["status"]}


@router.get("/runs/{run_id}", response_model=RunSnapshotV1)
async def snapshot(run_id: UUID, request: Request, owner: Owner) -> dict[str, Any]:
    runs: Runs = request.app.state.runs
    async with runs.lock:
        await runs.recover(owner)
    row = await runs.database.snapshot(owner, run_id)
    if row is None:
        raise HTTPException(404, "run_not_found")
    return row


@router.get("/runs/{run_id}/telemetry", response_model=TelemetryV1)
async def telemetry(run_id: UUID, request: Request, owner: Owner) -> dict[str, Any]:
    runs: Runs = request.app.state.runs
    async with runs.lock:
        await runs.recover(owner)
    database: Database = request.app.state.database
    attempts = await database.telemetry(owner, run_id)
    if attempts is None:
        raise HTTPException(404, "run_not_found")
    return {"run_id": run_id, "attempts": attempts}


@router.post("/routing/preview", response_model=RoutingDecision)
async def routing_preview(
    payload: RoutingRequest, request: Request, owner: Owner
) -> RoutingDecision:
    try:
        return await preview(
            request.app.state.routing, owner, payload, request.state.request_started
        )
    except RoutingFailure as exc:
        raise HTTPException(exc.status, exc.code) from None


@router.get("/runs/{run_id}/routing", response_model=RoutingHistory)
async def routing_history(
    run_id: UUID, request: Request, owner: Owner
) -> dict[str, Any]:
    row = await request.app.state.database.route_history(owner, run_id)
    if row is None:
        raise HTTPException(404, "run_not_found")
    return row


@router.get("/routing/policies", response_model=list[PolicyStatus])
async def routing_policies(request: Request, owner: Owner) -> list[PolicyStatus]:
    routing: Routing = request.app.state.routing
    return [
        PolicyStatus(
            mode=mode,
            version=VERSION,
            available=mode != "learned" or routing.error is None,
            authorized=mode != "learned" or owner in routing.experimental_owners,
            default=mode == "capability",
        )
        for mode in MODES
    ]


@router.get("/models/status", response_model=ArtifactStatus)
async def model_status(request: Request, owner: Owner) -> ArtifactStatus:
    return request.app.state.routing.status()
