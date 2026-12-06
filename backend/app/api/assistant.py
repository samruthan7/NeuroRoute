"""Public-ready conversational assistant, guest session, document, and observability APIs."""

import asyncio
import json
import secrets
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import AwareDatetime, Field, StringConstraints

from backend.app.agent.contracts import AgentTurnRequest, ConversationTurn
from backend.app.api.routes import Owner
from backend.app.execution import nli
from backend.app.persistence.graphs import embedding_space_id
from backend.app.providers.contracts import ProviderError
from backend.app.schemas import Contract
from backend.app.tools.document_extract import (
    MAX_DOCUMENT_BYTES,
    chunk_text,
    detect_format,
    extract_document_text,
)

router = APIRouter()


class ConversationCreateRequest(Contract):
    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ] = "New conversation"


class ConversationRenameRequest(Contract):
    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]


class ChatSubmitRequest(Contract):
    conversation_id: UUID | None = None
    prompt: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12_000)
    ]
    mode: Literal["fast", "adaptive", "thorough"] = "adaptive"
    routing_mode: Literal[
        "adaptive", "capability", "learned", "fixed_fast", "fixed_strong"
    ] = "adaptive"
    preview_only: bool = False
    document_ids: tuple[UUID, ...] = Field((), max_length=5)
    images: tuple[dict[str, Any], ...] = Field((), max_length=3)
    audio: dict[str, Any] | None = None
    structured_fields: tuple[str, ...] = Field((), max_length=8)
    truncate_from_message_id: UUID | None = None


class FeedbackCreateRequest(Contract):
    execution_id: UUID
    rating: Literal["helpful", "unhelpful"]
    comment: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None
    ) = None


@router.post("/guest/session", status_code=201)
async def create_guest_session(
    request: Request,
    x_neuroroute_guest_secret: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    state = request.app.state
    expected = state.settings.guest_provision_secret
    if expected is not None and (
        not x_neuroroute_guest_secret
        or not secrets.compare_digest(
            x_neuroroute_guest_secret, expected.get_secret_value()
        )
    ):
        raise HTTPException(403, "guest_provision_forbidden")
    limiter = getattr(state, "guest_limit", None)
    if limiter is not None and (retry := limiter.retry_after()) is not None:
        raise HTTPException(
            429, "guest_rate_limited", headers={"Retry-After": str(retry)}
        )
    token = secrets.token_urlsafe(32)[:43]
    if len(token) != 43:
        token = (token + "A" * 43)[:43]
    subject = f"guest-{secrets.token_hex(12)}"
    expires_at = datetime.now(UTC) + timedelta(
        hours=state.settings.guest_session_ttl_hours
    )
    owner_id = await state.assistant_store.provision_guest(
        subject=subject, token=token, expires_at=expires_at
    )
    return {
        "workspace_id": str(owner_id),
        "token": token,
        "expires_at": expires_at.isoformat(),
    }


@router.get("/assistant/status")
async def assistant_status(request: Request) -> dict[str, Any]:
    state = request.app.state
    await state.provider_registry.refresh_local_availability()
    models = state.provider_registry.list_models()
    tools = state.tool_registry.list_tools()
    health = state.provider_registry.health.snapshots()
    available_models = [m for m in models if m.available]
    nli_enabled = bool(getattr(state.settings, "neuroroute_enable_nli", True))
    nli_ok = nli_enabled and nli.readiness().available
    return {
        "live_inference_available": any(
            "text" in m.modalities for m in available_models
        ),
        "vision_available": any("vision" in m.modalities for m in available_models),
        "audio_available": any("audio" in m.modalities for m in available_models),
        "embedding_available": any(
            "embedding" in m.modalities for m in available_models
        ),
        "nli_available": nli_ok,
        "trained_estimators_available": state.routing.error is None,
        "models": [m.model_dump(mode="json") for m in models],
        "tools": [t.model_dump(mode="json") for t in tools],
        "provider_health": [
            {
                "provider": h.provider,
                "model_id": h.model_id,
                "circuit_state": h.circuit_state,
                "recent_requests": h.recent_requests,
                "error_rate": round(h.error_rate, 3),
                "rate_limit_hits": h.rate_limit_hits,
                "avg_latency_ms": h.avg_latency_ms,
                "available": h.available,
            }
            for h in health
        ],
        "quota": state.daily_quota.snapshot()
        if getattr(state, "daily_quota", None) is not None
        else None,
    }


@router.get("/assistant/conversations")
async def list_conversations(request: Request, owner: Owner) -> list[dict[str, Any]]:
    return await request.app.state.assistant_store.list_conversations(owner)


@router.post("/assistant/conversations", status_code=201)
async def create_conversation(
    payload: ConversationCreateRequest, request: Request, owner: Owner
) -> dict[str, Any]:
    return await request.app.state.assistant_store.create_conversation(
        owner, title=payload.title
    )


@router.patch("/assistant/conversations/{conversation_id}")
async def rename_conversation(
    conversation_id: UUID,
    payload: ConversationRenameRequest,
    request: Request,
    owner: Owner,
) -> dict[str, Any]:
    row = await request.app.state.assistant_store.rename_conversation(
        owner, conversation_id, payload.title
    )
    if row is None:
        raise HTTPException(404, "conversation_not_found")
    return row


@router.delete("/assistant/conversations/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: UUID, request: Request, owner: Owner
) -> None:
    deleted = await request.app.state.assistant_store.delete_conversation(
        owner, conversation_id
    )
    if not deleted:
        raise HTTPException(404, "conversation_not_found")


@router.get("/assistant/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: UUID, request: Request, owner: Owner
) -> list[dict[str, Any]]:
    conv = await request.app.state.assistant_store.get_conversation(
        owner, conversation_id
    )
    if conv is None:
        raise HTTPException(404, "conversation_not_found")
    return await request.app.state.assistant_store.list_messages(owner, conversation_id)


@router.post("/assistant/chat")
async def chat_stream(
    payload: ChatSubmitRequest, request: Request, owner: Owner
) -> StreamingResponse:
    state = request.app.state
    store = state.assistant_store
    daily_quota = getattr(state, "daily_quota", None)
    if not payload.preview_only and daily_quota is not None:
        est_neurons = 220 if (payload.images or payload.audio) else 120
        if (
            quota_err := daily_quota.check_and_reserve(
                owner, estimated_neurons=est_neurons
            )
        ) is not None:
            raise HTTPException(429, quota_err)
    for doc_id in payload.document_ids:
        if not await state.graph_store.has_document(owner, doc_id):
            raise HTTPException(404, "document_not_found")

    if payload.conversation_id is not None:
        conv = await store.get_conversation(owner, payload.conversation_id)
        if conv is None:
            raise HTTPException(404, "conversation_not_found")
        if payload.truncate_from_message_id is not None:
            await store.truncate_messages_from(
                owner, payload.conversation_id, payload.truncate_from_message_id
            )
    else:
        conv = await store.create_conversation(
            owner, title=payload.prompt[:64].strip() or "New conversation"
        )
    conv_id: UUID = conv["id"]

    prior = await store.list_messages(owner, conv_id, limit=24)
    history = tuple(
        ConversationTurn(role=row["role"], content=row["content"])
        for row in prior[-12:]
    )

    attachments_meta: list[dict[str, Any]] = [
        {"type": "document", "id": str(doc_id)} for doc_id in payload.document_ids
    ]
    if payload.images:
        attachments_meta.extend(
            {"type": "image", "filename": str(img.get("filename") or "image")}
            for img in payload.images
        )
    if payload.audio:
        attachments_meta.append(
            {"type": "audio", "filename": str(payload.audio.get("filename") or "audio")}
        )

    exec_id = uuid4()
    if not payload.preview_only:
        await store.add_message(
            owner,
            conversation_id=conv_id,
            role="user",
            content=payload.prompt,
            attachments=attachments_meta,
        )

    agent_req = AgentTurnRequest.model_validate(
        {
            "conversation_id": conv_id,
            "prompt": payload.prompt,
            "mode": payload.mode,
            "routing_mode": payload.routing_mode,
            "preview_only": payload.preview_only,
            "document_ids": payload.document_ids,
            "images": payload.images,
            "audio": payload.audio,
            "structured_fields": payload.structured_fields,
            "history": history,
        }
    )

    cancel_event = asyncio.Event()
    state.assistant_cancellations[exec_id] = cancel_event

    async def stream():
        events_log: list[dict[str, Any]] = []
        routing_data: dict[str, Any] = {}
        graph_data: dict[str, Any] = {}
        verification_data: dict[str, Any] = {}
        telemetry_data: dict[str, Any] = {}
        citations_data: list[dict[str, Any]] = []
        tool_results_data: list[dict[str, Any]] = []
        escalations_data: list[dict[str, Any]] = []
        answer_text = ""
        final_status = "completed"
        termination_reason: str | None = None
        task_category = "general_qa"
        complexity = "medium"
        execution_created = False

        semaphore = getattr(state, "inference_semaphore", None)
        gate = semaphore if semaphore is not None else nullcontext()
        try:
            async with gate:
                async for event in state.agent.run_stream(
                    owner,
                    agent_req,
                    execution_id=exec_id,
                    cancel_event=cancel_event,
                ):
                    if await request.is_disconnected():
                        cancel_event.set()
                    ev_dict = event.model_dump(mode="json")
                    if event.kind != "response.delta":
                        events_log.append(ev_dict)
                    if event.kind == "input.analyzed":
                        task_category = str(
                            event.payload.get("task_category") or task_category
                        )
                        complexity = str(
                            event.payload.get("complexity_level") or complexity
                        )
                        if not payload.preview_only and not execution_created:
                            await store.create_execution(
                                owner,
                                execution_id=exec_id,
                                conversation_id=conv_id,
                                mode=payload.mode,
                                task_category=task_category,
                                complexity=complexity,
                                prompt_preview=payload.prompt,
                            )
                            execution_created = True
                    elif event.kind == "routing.evaluated":
                        routing_data = event.payload
                    elif event.kind in {"graph.compiled", "graph.revised"}:
                        graph_data = event.payload
                    elif event.kind == "response.delta":
                        if event.payload.get("replace"):
                            answer_text = str(event.payload.get("text") or "")
                        else:
                            answer_text += str(event.payload.get("text") or "")
                    elif event.kind in {
                        "execution.completed",
                        "execution.abstained",
                        "execution.failed",
                        "execution.cancelled",
                    }:
                        if event.kind == "execution.abstained":
                            final_status = "abstained"
                        elif event.kind == "execution.failed":
                            final_status = "failed"
                        elif event.kind == "execution.cancelled":
                            final_status = "cancelled"
                        else:
                            final_status = "completed"
                        if event.payload.get("answer"):
                            answer_text = str(event.payload["answer"])
                        verification_data = event.payload.get("verification") or {}
                        telemetry_data = event.payload.get("telemetry") or {}
                        citations_data = event.payload.get("citations") or []
                        tool_results_data = event.payload.get("tool_results") or []
                        escalations_data = event.payload.get("escalations") or []
                        if event.payload.get("graph"):
                            graph_data = event.payload["graph"]
                        termination_reason = telemetry_data.get("termination_reason")

                    payload_out = ev_dict | {"conversation_id": str(conv_id)}
                    yield f"id: {event.sequence}\nevent: {event.kind}\ndata: {json.dumps(payload_out, default=str)}\n\n"
        finally:
            state.assistant_cancellations.pop(exec_id, None)
            if not payload.preview_only and execution_created:
                await store.finalize_execution(
                    owner,
                    execution_id=exec_id,
                    status=final_status,
                    answer_preview=answer_text,
                    routing=routing_data,
                    graph=graph_data,
                    events=events_log,
                    verification=verification_data,
                    telemetry=telemetry_data,
                    citations=citations_data,
                    tool_results=tool_results_data,
                    escalations=escalations_data,
                    termination_reason=termination_reason,
                )
                if answer_text.strip():
                    await store.add_message(
                        owner,
                        conversation_id=conv_id,
                        role="assistant",
                        content=answer_text,
                        execution_id=exec_id,
                        metadata={
                            "status": final_status,
                            "telemetry": telemetry_data,
                            "verification": verification_data,
                            "citations": citations_data,
                        },
                    )
                tok = telemetry_data.get("output_tokens") or 0
                await store.update_conversation_memory(
                    owner,
                    conv_id,
                    context_tokens_used=int(tok),
                )

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/assistant/executions/{execution_id}/cancel")
async def cancel_execution(
    execution_id: UUID, request: Request, owner: Owner
) -> dict[str, str]:
    ev = request.app.state.assistant_cancellations.get(execution_id)
    if ev is not None:
        ev.set()
        return {"execution_id": str(execution_id), "status": "cancelling"}
    row = await request.app.state.assistant_store.get_execution(owner, execution_id)
    if row is None:
        raise HTTPException(404, "execution_not_found")
    return {"execution_id": str(execution_id), "status": row["status"]}


@router.get("/assistant/executions")
async def list_executions(
    request: Request,
    owner: Owner,
    search: Annotated[str | None, Query(max_length=120)] = None,
    category: Annotated[str | None, Query(max_length=40)] = None,
    model: Annotated[str | None, Query(max_length=80)] = None,
    verification: Annotated[str | None, Query(max_length=40)] = None,
    escalated: bool | None = None,
    created_from: AwareDatetime | None = None,
    created_before: AwareDatetime | None = None,
    sort_by: Literal["recent", "duration_desc", "duration_asc"] = "recent",
    limit: Annotated[int, Query(ge=1, le=50)] = 30,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
) -> list[dict[str, Any]]:
    return await request.app.state.assistant_store.list_executions(
        owner,
        search=search,
        category=category,
        model=model,
        verification_status=verification,
        escalated=escalated,
        created_from=created_from,
        created_before=created_before,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )


@router.get("/assistant/executions/{execution_id}")
async def get_execution(
    execution_id: UUID, request: Request, owner: Owner
) -> dict[str, Any]:
    row = await request.app.state.assistant_store.get_execution(owner, execution_id)
    if row is None:
        raise HTTPException(404, "execution_not_found")
    return row


@router.get("/assistant/executions/{execution_id}/report")
async def export_execution_report(
    execution_id: UUID,
    request: Request,
    owner: Owner,
    format: Literal["json", "markdown"] = "json",
):
    row = await request.app.state.assistant_store.get_execution(owner, execution_id)
    if row is None:
        raise HTTPException(404, "execution_not_found")
    report_obj = {
        "execution_id": str(row["id"]),
        "status": row["status"],
        "mode": row["mode"],
        "task_category": row["task_category"],
        "complexity": row["complexity"],
        "prompt": row["prompt_preview"],
        "answer": row["answer_preview"],
        "routing": row["routing"],
        "graph": row["graph"],
        "verification": row["verification"],
        "escalations": row["escalations"],
        "citations": row["citations"],
        "tool_results": row["tool_results"],
        "telemetry": row["telemetry"],
        "termination_reason": row["termination_reason"],
        "created_at": str(row["created_at"]),
        "finished_at": str(row["finished_at"]),
    }
    if format == "json":
        return report_obj
    telemetry = row.get("telemetry") or {}
    routing = row.get("routing") or {}
    ver = row.get("verification") or {}
    md = "\n".join(
        [
            f"# NeuroRoute Execution Report `{row['id']}`",
            "",
            f"- **Status:** {row['status']}",
            f"- **Mode:** {row['mode']}",
            f"- **Task Category:** {row['task_category']} ({row['complexity']} complexity)",
            f"- **Selected Model:** {routing.get('selected_model') or 'None'} ({routing.get('selected_provider') or 'N/A'})",
            f"- **Routing Policy:** {routing.get('policy_used') or 'N/A'}",
            f"- **Verification Status:** {ver.get('status') or 'N/A'}",
            f"- **Termination Reason:** {row.get('termination_reason') or 'N/A'}",
            f"- **Wall Time (ms):** {telemetry.get('total_wall_ms')}",
            f"- **Tokens (in/out):** {telemetry.get('input_tokens')} / {telemetry.get('output_tokens')}",
            "",
            "## Question",
            row["prompt_preview"] or "",
            "",
            "## Answer",
            row["answer_preview"] or "",
            "",
            "## Routing Explanation",
            str(routing.get("explanation") or ""),
            "",
        ]
    )
    return PlainTextResponse(md, media_type="text/markdown")


@router.post("/assistant/feedback", status_code=201)
async def submit_feedback(
    payload: FeedbackCreateRequest, request: Request, owner: Owner
) -> dict[str, Any]:
    row = await request.app.state.assistant_store.save_feedback(
        owner,
        execution_id=payload.execution_id,
        rating=payload.rating,
        comment=payload.comment,
    )
    if row is None:
        raise HTTPException(404, "execution_not_found")
    return row


@router.get("/assistant/analytics")
async def get_analytics(request: Request, owner: Owner) -> dict[str, Any]:
    return await request.app.state.assistant_store.analytics_summary(owner)


@router.get("/assistant/documents")
async def list_documents(request: Request, owner: Owner) -> list[dict[str, Any]]:
    return await request.app.state.graph_store.list_documents(owner)


@router.post("/assistant/documents", status_code=201)
async def upload_document(
    request: Request,
    owner: Owner,
    file: Annotated[UploadFile, File(...)],
) -> dict[str, Any]:
    state = request.app.state
    filename = (file.filename or "document.txt")[:180]
    fmt = detect_format(filename, file.content_type)
    if fmt is None:
        raise HTTPException(422, "unsupported_document_format")
    raw = await file.read(MAX_DOCUMENT_BYTES + 1)
    if len(raw) > MAX_DOCUMENT_BYTES:
        raise HTTPException(413, "document_too_large")
    try:
        text, meta = extract_document_text(raw, fmt)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None

    chunks = chunk_text(text)
    if not chunks:
        raise HTTPException(422, "empty_document")

    await state.provider_registry.refresh_local_availability()
    embed_models = state.provider_registry.candidates_for(modality="embedding")
    vectors: list[list[float]] | None = None
    embed_model_name = "lexical-only"
    embed_digest = "lexical-only"
    for model in embed_models:
        try:
            prov = state.provider_registry.get_provider(model.provider)
            res = await prov.embed(model.model_name, chunks[:8], dimensions=384)
            vectors = res.vectors
            chunks = chunks[:8]
            embed_model_name = f"{model.provider}:{model.model_name}"
            embed_digest = embedding_space_id(model.provider, model.model_name, 384)
            break
        except ProviderError:
            continue

    doc_id = await state.graph_store.ingest(
        owner,
        filename,
        text,
        chunks,
        vectors,
        embed_model_name,
        embed_digest,
    )
    return {
        "document_id": str(doc_id),
        "source": filename,
        "chunks": len(chunks),
        "embedding_method": "vector_384" if vectors is not None else "lexical_fallback",
        "embedding_space": embed_digest,
        "meta": meta,
    }


@router.post("/assistant/documents/{document_id}/reindex")
async def reindex_document(
    document_id: UUID, request: Request, owner: Owner
) -> dict[str, Any]:
    state = request.app.state
    chunks = await state.graph_store.list_document_chunks(owner, document_id)
    if not chunks:
        raise HTTPException(404, "document_not_found")
    await state.provider_registry.refresh_local_availability()
    embed_models = state.provider_registry.candidates_for(modality="embedding")
    texts = [str(row["content"]) for row in chunks]
    for model in embed_models:
        try:
            prov = state.provider_registry.get_provider(model.provider)
            res = await prov.embed(model.model_name, texts, dimensions=384)
            embed_model_name = f"{model.provider}:{model.model_name}"
            embed_digest = embedding_space_id(model.provider, model.model_name, 384)
            updated = await state.graph_store.update_document_embeddings(
                owner, document_id, res.vectors, embed_model_name, embed_digest
            )
            return {
                "document_id": str(document_id),
                "chunks": updated,
                "embedding_space": embed_digest,
            }
        except ProviderError:
            continue
    raise HTTPException(503, "embedding_provider_unavailable")


@router.delete("/assistant/documents/{document_id}", status_code=204)
async def delete_document(document_id: UUID, request: Request, owner: Owner) -> None:
    deleted = await request.app.state.graph_store.delete_document(owner, document_id)
    if not deleted:
        raise HTTPException(404, "document_not_found")
