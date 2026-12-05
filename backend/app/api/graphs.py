"""Authenticated graph submission, evidence ingestion and persisted SSE replay."""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from psycopg import Error as DatabaseError
from pydantic import AwareDatetime, Field, StringConstraints

from backend.app.adapters.contracts import ExecutionContext
from backend.app.api.routes import Owner
from backend.app.execution.dag import Binding, Graph, Node, revisable_outputs
from backend.app.execution.graph_compiler import GraphRequest, compile_graph
from backend.app.execution.verification import Features, decide
from backend.app.persistence.graphs import InactiveGraph
from backend.app.routing.contracts import RoutingRequest
from backend.app.routing.submission import RoutingFailure
from backend.app.routing.submission import preview as preview_route
from backend.app.schemas import (
    Contract,
    EmbeddingInput,
    EmbeddingOutput,
    RunBudgetV1,
    SymbolicInput,
)

router = APIRouter()
TERMINAL = {"completed", "failed", "timed_out", "cancelled", "abstained"}
GraphPolicy = Literal["capability", "learned", "fixed-strong"]


class ExecutionSummary(Contract):
    id: UUID
    status: str
    family: str
    created_at: datetime
    policy: GraphPolicy | None


class EvidenceSummary(Contract):
    id: UUID
    source: str


class RetrievedChunk(Contract):
    document_id: UUID
    chunk_id: UUID
    source: str
    similarity: float | None = Field(ge=-1, le=1)


class RetrievalBatch(Contract):
    sequence: int
    node_id: str
    chunks: list[RetrievedChunk]


class RetrievalSummary(Contract):
    metric: Literal["cosine_similarity"] = "cosine_similarity"
    batches: list[RetrievalBatch]


@router.get("/session")
async def session(owner: Owner) -> dict[str, UUID]:
    return {"workspace_id": owner}


@router.get("/graphs", response_model=list[ExecutionSummary])
async def history(
    request: Request,
    owner: Owner,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    status: Literal[
        "queued",
        "running",
        "completed",
        "failed",
        "timed_out",
        "cancelled",
        "abstained",
    ]
    | None = None,
    policy: GraphPolicy | None = None,
    created_from: AwareDatetime | None = None,
    created_before: AwareDatetime | None = None,
    task: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]
    | None = None,
) -> list[dict]:
    if created_from and created_before and created_from >= created_before:
        raise HTTPException(422, "invalid_history_date_range")
    async with request.app.state.database.transaction(owner) as db:
        rows = await db.execute(
            """
            SELECT id, status, definition->>'family' AS family,
                   (definition->>'created_at')::timestamptz AS created_at,
                   routing->>'policy' AS policy
            FROM neuroroute.graphs
            WHERE owner_id=%s AND (%s::text IS NULL OR status=%s)
                AND (%s::text IS NULL OR routing->>'policy'=%s)
                AND (%s::timestamptz IS NULL OR (definition->>'created_at')::timestamptz >= %s)
                AND (%s::timestamptz IS NULL OR (definition->>'created_at')::timestamptz < %s)
                AND (%s::text IS NULL OR strpos(
                    lower(definition #>> '{nodes,0,constants,text}'), lower(%s)) > 0)
            ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s
            """,
            (
                owner,
                status,
                status,
                policy,
                policy,
                created_from,
                created_from,
                created_before,
                created_before,
                task,
                task,
                limit,
                offset,
            ),
        )
        return await rows.fetchall()


@router.get("/evidence", response_model=list[EvidenceSummary])
async def evidence(
    request: Request,
    owner: Owner,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[dict]:
    async with request.app.state.database.transaction(owner) as db:
        rows = await db.execute(
            """
            SELECT id, source FROM neuroroute.evidence_documents
            WHERE owner_id=%s ORDER BY source, id LIMIT %s OFFSET %s
            """,
            (owner, limit, offset),
        )
        return await rows.fetchall()


class EvidenceRequest(Contract):
    source: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)
    ]
    content: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3072)
    ]


async def compile_request(
    payload: GraphRequest, request: Request, owner: UUID
) -> tuple[Graph, dict]:
    state = request.app.state
    if payload.document_id and not await state.graph_store.has_document(
        owner, payload.document_id
    ):
        raise HTTPException(404, "evidence_not_found")
    try:
        return await compile_graph(
            payload, state.routing, owner, request.state.request_started
        )
    except RoutingFailure as exc:
        raise HTTPException(exc.status, exc.code) from None


@router.post("/graphs/compile", response_model=Graph)
async def preview(payload: GraphRequest, request: Request, owner: Owner) -> Graph:
    try:
        async with asyncio.timeout_at(
            request.state.request_started + payload.budget.deadline_seconds
        ):
            graph, _ = await compile_request(payload, request, owner)
            return graph
    except TimeoutError:
        raise HTTPException(504, "deadline_exceeded") from None


def start_graph(
    state,
    graph,
    deadline,
    *,
    checkpoint=None,
    uncertain=None,
    settled=None,
    recovering=False,
    verification_checkpoint=None,
    verification_interrupted=False,
):
    store = state.graph_store

    async def before_dispatch():
        # Serialize admission with the owner cancellation commit and local cancellation signal.
        async with state.graph_lock:
            if task.done() or task.cancelling():
                raise asyncio.CancelledError
            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError

    async def record(kind, node, data):
        await store.record(graph, kind, node, data)

    async def retrieve(vector, excluded_hashes=()):
        return await store.retrieve(
            graph.owner_id,
            graph.document_id,
            vector,
            excluded_hashes=excluded_hashes,
            before_dispatch=before_dispatch,
        )

    async def work():
        current = graph
        retained_outputs = checkpoint
        interrupted_nodes = uncertain
        settled_nodes = settled
        saved_verification = verification_checkpoint
        interrupted_verification = verification_interrupted

        async def revise_automatically(outputs: dict[str, dict], features: Features):
            nonlocal current, retained_outputs
            symbolic = current.verification_expression is not None
            if symbolic:
                revised, action, key = (
                    arithmetic_revision(current),
                    "symbolic_correction",
                    "automatic-arithmetic-v1",
                )
            elif current.retrieval_output_tokens:
                revised, action, key = (
                    retrieval_revision(current),
                    "additional_retrieval",
                    "automatic-retrieval-v1",
                )
            else:
                revised, action, key = (
                    larger_model_revision(current),
                    "larger_model",
                    "automatic-larger_model-v1",
                )
            minimum_seconds = 10
            reason = decide(features, completed=True, eligible_escalation=True).reason
            metadata = {
                "schema_version": "escalation-v1",
                "revision": current.revision,
                "action": action,
                "reason": reason,
            }
            if len(revised.nodes) + 1 > current.max_attempts:
                await record(
                    "escalation.rejected",
                    None,
                    metadata | {"reason": "remaining_budget"},
                )
                return False
            retained = revisable_outputs(current, revised, set(outputs), state.registry)
            pending = len(revised.nodes) - len(retained)
            if (
                len(current.nodes) + pending + 2 > current.max_attempts
                or asyncio.get_running_loop().time() + minimum_seconds >= deadline
            ):
                await record(
                    "escalation.rejected",
                    None,
                    metadata | {"reason": "remaining_budget"},
                )
                return False
            if action == "additional_retrieval":
                metadata |= {
                    "reason": features.findings[0].reason,
                    "excluded_chunk_ids": [
                        chunk["chunk_id"] for chunk in outputs["prompt"]["evidence"]
                    ],
                    "reserved_output_tokens": current.retrieval_output_tokens,
                }
            if action == "larger_model":
                now = asyncio.get_running_loop().time()
                generation = next(
                    node for node in revised.nodes if node.id == "generate"
                )
                text = outputs[generation.inputs["text"].node][
                    generation.inputs["text"].field
                ]
                try:
                    route = await preview_route(
                        state.routing,
                        current.owner_id,
                        RoutingRequest(
                            text=text,
                            max_latency_ms=(deadline - now - 2) * 1000,
                            max_output_tokens=generation.output_tokens,
                            allowed_routes=frozenset(("qwen-strong",)),
                        ),
                        now,
                    )
                except RoutingFailure as exc:
                    await record(
                        "escalation.rejected", None, metadata | {"reason": exc.code}
                    )
                    return False
                candidate = route.decision.candidates["qwen-strong"]
                metadata |= {
                    "from_component": "qwen-fast",
                    "to_component": "qwen-strong",
                    "reserved_output_tokens": generation.output_tokens,
                    "remaining_ms_at_selection": route.runtime.remaining_ms,
                    "resident_models": route.runtime.resident_models,
                    "predicted_latency_ms": candidate.latency,
                    "budget_latency_ms": candidate.budget_latency,
                    "latency_estimator": candidate.latency_estimator,
                    "switch_required": candidate.switch_required,
                    "candidate_reasons": candidate.reason_codes,
                }
                if route.decision.selected != "qwen-strong":
                    await record(
                        "escalation.rejected",
                        None,
                        metadata | {"reason": "larger_route_infeasible"},
                    )
                    return False
            row = await store.find(current.owner_id, graph_id=current.id)
            if row is None or not await store.revise(
                revised,
                row["event_cursor"],
                key,
                metadata,
                retained,
                automatic=True,
            ):
                raise InactiveGraph
            current = revised
            retained_outputs = {key: outputs[key] for key in retained}
            return True

        try:
            if recovering:
                await record(
                    "graph.recovered",
                    None,
                    {
                        "reason": "interrupted_execution",
                        "retained": sorted(checkpoint or ()),
                        "uncertain": sorted(uncertain or ()),
                    },
                )
            while True:
                result = await state.graph_executor.execute(
                    current,
                    deadline,
                    record,
                    retrieve,
                    retained_outputs,
                    interrupted_nodes,
                    settled_nodes,
                    verification_checkpoint=saved_verification,
                    verification_interrupted=interrupted_verification,
                    escalate=revise_automatically
                    if current.automatic_escalation
                    else None,
                    before_dispatch=before_dispatch,
                )
                if result["status"] != "escalated":
                    break
                interrupted_nodes = settled_nodes = saved_verification = None
                interrupted_verification = False
        except InactiveGraph:
            return
        except (DatabaseError, OSError):
            logging.getLogger(__name__).error("graph_journal_unavailable")

    task = asyncio.create_task(work())
    state.graph_jobs[graph.id] = task
    task.add_done_callback(
        lambda completed: (
            state.graph_jobs.pop(graph.id, None)
            if state.graph_jobs.get(graph.id) is completed
            else None
        )
    )


def journal(row, events):
    graph = Graph.model_validate(row["definition"])
    created = events[0]
    raw = created["payload"].get("expires")
    expires = datetime.fromisoformat(raw) if raw else graph.created_at
    checkpoint = {}
    uncertain = set()
    settled = {}
    for event in events:
        node, kind, payload = event["node_id"], event["kind"], event["payload"]
        if kind == "graph.revised":
            graph = Graph.model_validate(payload["definition"])
            checkpoint = {
                key: value
                for key, value in checkpoint.items()
                if key in payload["retained"]
            }
            uncertain.clear()
            settled.clear()
        elif kind == "node.started":
            uncertain.add(node)
        elif kind == "node.completed" and payload.get("output") is not None:
            checkpoint[node] = payload["output"]
            uncertain.discard(node)
        elif kind in ("node.failed", "node.skipped", "node.completed"):
            uncertain.discard(node)
            settled[node] = payload.get("status") or kind.removeprefix("node.")
    return graph, expires, checkpoint, uncertain, settled


@router.post("/graphs/execute", status_code=202)
async def execute(
    payload: GraphRequest,
    request: Request,
    owner: Owner,
    idempotency_key: Annotated[
        str, Header(min_length=1, max_length=128, pattern=r"^[!-~]+$")
    ],
) -> dict:
    state = request.app.state
    deadline = request.state.request_started + payload.budget.deadline_seconds
    store = state.graph_store
    try:
        async with asyncio.timeout_at(deadline):
            async with state.graph_lock:
                row = await store.find(owner, key=idempotency_key)
                if row:
                    if row["definition"]["task_ref"] != payload.fingerprint():
                        raise HTTPException(409, "idempotency_conflict")
                    return {"graph_id": row["id"], "status": row["status"]}
                if len(state.graph_jobs) >= 4:
                    raise HTTPException(503, "dispatcher_busy")
                graph, routing = await compile_request(payload, request, owner)
                remaining = deadline - asyncio.get_running_loop().time()
                expires = datetime.now(UTC) + timedelta(seconds=remaining)
                if not await store.create(graph, idempotency_key, routing, expires):
                    raise HTTPException(409, "idempotency_conflict")
                start_graph(state, graph, deadline)
    except TimeoutError:
        raise HTTPException(504, "deadline_exceeded") from None
    return {"graph_id": graph.id, "status": "queued"}


async def lookup(graph_id: UUID, request: Request, owner: UUID) -> dict:
    row = await request.app.state.graph_store.find(owner, graph_id=graph_id)
    if row is None:
        raise HTTPException(404, "graph_not_found")
    state = request.app.state
    if row["status"] not in TERMINAL and graph_id not in state.graph_jobs:
        async with state.graph_lock:
            row = await state.graph_store.find(owner, graph_id=graph_id)
            if (
                row["status"] not in TERMINAL
                and graph_id not in state.graph_jobs
                and len(state.graph_jobs) < 4
            ):
                history = await state.graph_store.events(owner, graph_id)
                graph, expires, checkpoint, uncertain, settled = journal(row, history)
                deadline = (
                    asyncio.get_running_loop().time()
                    + (expires - datetime.now(UTC)).total_seconds()
                )
                verification = [
                    event
                    for event in history
                    if event["kind"].startswith("verification.")
                    and event["payload"].get("revision") == graph.revision
                ]
                saved = next(
                    (
                        event["payload"]
                        for event in reversed(verification)
                        if event["kind"] == "verification.completed"
                    ),
                    None,
                )
                start_graph(
                    state,
                    graph,
                    deadline,
                    checkpoint=checkpoint,
                    uncertain=uncertain,
                    settled=settled,
                    recovering=True,
                    verification_checkpoint=saved,
                    verification_interrupted=bool(verification and saved is None),
                )
    return row


class RevisionRequest(Contract):
    node_id: str
    calculation: SymbolicInput
    operation: Literal["replace", "add_branch"] = "replace"


def retrieval_revision(original: Graph) -> Graph:
    if (
        original.revision
        or original.family != "evidence"
        or not original.document_id
        or not original.verify_answer
        or not original.retrieval_output_tokens
    ):
        raise ValueError("invalid_retrieval_revision")
    nodes = {node.id: node for node in original.nodes}
    embed = nodes["embed"].model_copy(
        update={
            "id": "retry-embed",
            "inputs": {"texts": Binding(node="analysis", field="retry_texts")},
        }
    )
    search = Node(
        id="retry-retrieve",
        operation="retrieve_more",
        resource="database",
        dependencies=("retry-embed", "prompt"),
        constants={"question": nodes["analysis"].constants["text"]},
        inputs={
            "vectors": Binding(node="retry-embed", field="vectors"),
            "previous": Binding(node="prompt", field="evidence"),
        },
        output=("text", "evidence"),
    )
    generate = nodes["generate"].model_copy(
        update={
            "dependencies": ("retry-retrieve",),
            "inputs": {"text": Binding(node="retry-retrieve", field="text")},
            "output_tokens": original.retrieval_output_tokens,
        }
    )
    result = nodes["result"].model_copy(
        update={
            "dependencies": ("generate", "retry-retrieve"),
            "inputs": {
                "answer": Binding(node="generate", field="answer"),
                "evidence": Binding(node="retry-retrieve", field="evidence"),
            },
        }
    )
    return original.model_copy(
        update={
            "nodes": (
                nodes["analysis"],
                nodes["embed"],
                nodes["retrieve"],
                nodes["prompt"],
                embed,
                search,
                generate,
                result,
            ),
            "revision": 1,
            "parent_revision": 0,
            "revision_reason": "RETRIEVAL_ESCALATION",
        }
    )


def larger_model_revision(original: Graph) -> Graph:
    initial = next(node for node in original.nodes if node.id == "generate")
    reserve = original.escalation_output_tokens
    if (
        original.revision
        or not original.verify_answer
        or original.family != "language"
        or original.verification_expression is not None
        or not original.required_json_fields
        or initial.component != "qwen-fast"
        or not reserve
        or sum(node.output_tokens for node in original.nodes) + reserve
        > original.budget.max_output_tokens
    ):
        raise ValueError("invalid_larger_model_revision")
    replacement = initial.model_copy(
        update={"component": "qwen-strong", "output_tokens": reserve}
    )
    return original.model_copy(
        update={
            "nodes": tuple(
                replacement if node.id == initial.id else node
                for node in original.nodes
            ),
            "revision": 1,
            "parent_revision": 0,
            "revision_reason": "LARGER_MODEL",
        }
    )


def arithmetic_revision(original: Graph) -> Graph:
    if original.verification_expression is None:
        raise ValueError("missing_verification_expression")
    analysis = next(node for node in original.nodes if node.id == "analysis")
    calculation = Node(
        id="calculate-1",
        operation="adapter",
        component="symbolic",
        resource="isolated_cpu",
        constants={
            "operation": "arithmetic",
            "expression": original.verification_expression,
        },
        dependencies=(analysis.id,),
        output=("result",),
    )
    result = Node(
        id="result",
        operation="format",
        dependencies=(calculation.id,),
        inputs={"exact": Binding(node=calculation.id, field="result")},
        output=("answer",),
    )
    return original.model_copy(
        update={
            "nodes": (analysis, calculation, result),
            "family": "symbolic",
            "revision": 1,
            "parent_revision": 0,
            "revision_reason": "ARITHMETIC_CORRECTION",
        }
    )


def revision_graph(original: Graph, payload: RevisionRequest) -> Graph:
    target = next((node for node in original.nodes if node.id == payload.node_id), None)
    if target is None or target.component != "symbolic":
        raise HTTPException(422, "invalid_revision_target")
    if payload.operation == "replace":
        replacement = target.model_copy(
            update={"constants": payload.calculation.model_dump()}
        )
        nodes = tuple(
            replacement if node.id == target.id else node for node in original.nodes
        )
        family, reason = original.family, "MANUAL_REPLACEMENT"
    else:
        if original.family != "symbolic":
            raise HTTPException(422, "invalid_revision_family")
        branch = Node(
            id="calculate-2",
            operation="adapter",
            component="symbolic",
            resource="isolated_cpu",
            constants=payload.calculation.model_dump(),
            dependencies=target.dependencies,
            output=("result",),
        )
        aggregate = Node(
            id=original.outputs[0],
            operation="aggregate",
            dependencies=(target.id, branch.id),
            inputs={
                "left": Binding(node=target.id, field="result"),
                "right": Binding(node=branch.id, field="result"),
            },
            output=("answer",),
        )
        nodes = (
            *[node for node in original.nodes if node.id != aggregate.id],
            branch,
            aggregate,
        )
        family, reason = "parallel", "MANUAL_SYMBOLIC_BRANCH"
    return original.model_copy(
        update={
            "nodes": nodes,
            "family": family,
            "revision": 1,
            "parent_revision": 0,
            "revision_reason": reason,
        }
    )


@router.post("/graphs/{graph_id}/revisions", status_code=202)
async def revise(
    graph_id: UUID,
    payload: RevisionRequest,
    request: Request,
    owner: Owner,
    idempotency_key: Annotated[
        str, Header(min_length=1, max_length=128, pattern=r"^[!-~]+$")
    ],
) -> dict:
    state = request.app.state
    store = state.graph_store
    async with state.graph_lock:
        row = await store.find(owner, graph_id=graph_id)
        if row is None:
            raise HTTPException(404, "graph_not_found")
        history = await store.events(owner, graph_id)
        shape = payload.model_dump(mode="json", exclude_defaults=True)
        for event in history:
            data = event["payload"]
            if event["kind"] == "graph.revised" and data["key"] == idempotency_key:
                if data["request"] != shape:
                    raise HTTPException(409, "idempotency_conflict")
                return {"graph_id": graph_id, "revision": 1, "status": row["status"]}
        original, expires, checkpoint, _, _ = journal(row, history)
        if (
            original.verify_answer
            or original.revision
            or row["status"] not in ("completed", "failed")
        ):
            raise HTTPException(409, "revision_unavailable")
        if len(state.graph_jobs) >= 4:
            raise HTTPException(503, "dispatcher_busy")
        graph = revision_graph(original, payload)
        try:
            retained = revisable_outputs(
                original, graph, set(checkpoint), state.registry
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        attempted = sum(event["kind"] == "node.started" for event in history)
        used_tokens = sum(
            node.output_tokens
            for node in original.nodes
            if any(
                event["kind"] == "node.started" and event["node_id"] == node.id
                for event in history
            )
        )
        pending = [node for node in graph.nodes if node.id not in retained]
        remaining = (expires - datetime.now(UTC)).total_seconds()
        if (
            remaining <= 0
            or attempted + len(pending) > graph.max_attempts
            or used_tokens + sum(node.output_tokens for node in pending)
            > graph.budget.max_output_tokens
        ):
            raise HTTPException(409, "revision_budget_exhausted")
        deadline = asyncio.get_running_loop().time() + remaining
        if not await store.revise(
            graph, row["event_cursor"], idempotency_key, shape, retained
        ):
            raise HTTPException(409, "revision_conflict")
        start_graph(
            state,
            graph,
            deadline,
            checkpoint={node: checkpoint[node] for node in retained},
        )
        return {"graph_id": graph_id, "revision": 1, "status": "queued"}


@router.post("/graphs/{graph_id}/cancel")
async def cancel(graph_id: UUID, request: Request, owner: Owner) -> dict:
    state = request.app.state
    async with state.graph_lock:
        status, changed = await state.graph_store.cancel(owner, graph_id)
        if status is None:
            raise HTTPException(404, "graph_not_found")
        task = state.graph_jobs.get(graph_id)
        if changed and task is not None:
            task.cancel()
    return {"graph_id": graph_id, "status": status}


@router.get("/graphs/{graph_id}")
async def snapshot(graph_id: UUID, request: Request, owner: Owner) -> dict:
    return await lookup(graph_id, request, owner)


@router.get("/graphs/{graph_id}/nodes")
async def nodes(graph_id: UUID, request: Request, owner: Owner) -> dict:
    row = await lookup(graph_id, request, owner)
    events = await request.app.state.graph_store.events(owner, graph_id)
    return {
        "nodes": row["definition"]["nodes"],
        "node_events": [item for item in events if item["node_id"]],
    }


@router.get("/graphs/{graph_id}/telemetry")
async def telemetry(graph_id: UUID, request: Request, owner: Owner) -> dict:
    row = await lookup(graph_id, request, owner)
    events = await request.app.state.graph_store.events(owner, graph_id)
    return {
        "routing": row["routing"],
        "events": [
            event
            for event in events
            if "telemetry" in event["payload"]
            or event["kind"].removeprefix("graph.") in TERMINAL
        ],
    }


@router.get("/graphs/{graph_id}/verification")
async def verification(graph_id: UUID, request: Request, owner: Owner) -> dict:
    row = await lookup(graph_id, request, owner)
    events = await request.app.state.graph_store.events(owner, graph_id)
    return {
        "status": row["status"],
        "events": [
            event
            for event in events
            if event["kind"].startswith(("verification.", "escalation."))
            or event["kind"] == "graph.revised"
        ],
        "result": next(
            (
                event["payload"]
                for event in reversed(events)
                if event["sequence"] == row["event_cursor"]
                and event["kind"]
                in ("graph.completed", "graph.abstained", "graph.failed")
            ),
            None,
        )
        if row["definition"].get("verify_answer")
        else None,
    }


@router.get("/graphs/{graph_id}/retrieval", response_model=RetrievalSummary)
async def retrieval(graph_id: UUID, request: Request, owner: Owner) -> RetrievalSummary:
    if await request.app.state.graph_store.find(owner, graph_id=graph_id) is None:
        raise HTTPException(404, "graph_not_found")
    batches = []
    async with request.app.state.database.transaction(owner) as db:
        rows = await db.execute(
            """
            SELECT sequence, node_id, payload #> '{output,evidence}' AS chunks
            FROM neuroroute.graph_events
            WHERE owner_id=%s AND graph_id=%s AND kind='node.completed'
                AND node_id IN ('retrieve', 'retry-retrieve')
                AND jsonb_typeof(payload #> '{output,evidence}')='array'
            ORDER BY sequence LIMIT 24
            """,
            (owner, graph_id),
        )
        for row in await rows.fetchall():
            batches.append(
                RetrievalBatch(
                    sequence=row["sequence"],
                    node_id=row["node_id"],
                    chunks=[
                        RetrievedChunk(
                            document_id=chunk["document_id"],
                            chunk_id=chunk["chunk_id"],
                            source=chunk["source"],
                            similarity=chunk.get("similarity"),
                        )
                        for chunk in row["chunks"]
                    ],
                )
            )
    return RetrievalSummary(batches=batches)


@router.get("/graphs/{graph_id}/events")
async def events(
    graph_id: UUID,
    request: Request,
    owner: Owner,
    last_event_id: Annotated[int, Header(ge=0)] = 0,
) -> StreamingResponse:
    await lookup(graph_id, request, owner)
    store = request.app.state.graph_store

    async def stream():
        cursor = last_event_id
        while not await request.is_disconnected():
            row = await store.find(owner, graph_id=graph_id)
            if row is None:
                return
            for event in await store.events(owner, graph_id, cursor):
                cursor = event["sequence"]
                data = json.dumps(event | {"graph_id": str(graph_id)}, default=str)
                yield f"id: {cursor}\nevent: {event['kind']}\ndata: {data}\n\n"
            if row["status"] in TERMINAL and cursor >= row["event_cursor"]:
                return
            yield ": keepalive\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


@router.post("/evidence", status_code=201)
async def ingest(payload: EvidenceRequest, request: Request, owner: Owner) -> dict:
    state = request.app.state
    chunks = [
        payload.content[index : index + 512].strip()
        for index in range(0, len(payload.content), 512)
    ]
    chunks = [chunk for chunk in chunks if chunk]
    component = state.registry.get("minilm")
    deadline = request.state.request_started + 90
    try:
        async with asyncio.timeout_at(deadline):
            async with state.runs.dispatch_lock:
                result = await component.execute(
                    EmbeddingInput(texts=chunks),
                    ExecutionContext(deadline, RunBudgetV1(), 1),
                )
            attempt = result.attempts[-1]
            if (
                not isinstance(result.output, EmbeddingOutput)
                or not attempt.timing.model_digest
            ):
                raise HTTPException(503, "embedding_unavailable")
            document = await state.graph_store.ingest(
                owner,
                payload.source,
                payload.content,
                chunks,
                result.output.vectors,
                component.model,
                attempt.timing.model_digest,
            )
    except TimeoutError:
        raise HTTPException(504, "deadline_exceeded") from None
    except ValueError:
        raise HTTPException(422, "invalid_embedding") from None
    return {"document_id": document, "chunks": len(chunks), "telemetry": attempt.timing}
