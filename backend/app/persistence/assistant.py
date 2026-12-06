"""Owner-scoped persistence for conversations, messages, executions, feedback, and guests."""

from datetime import datetime
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from backend.app.persistence.database import Database


class AssistantStore:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def provision_guest(
        self, *, subject: str, token: str, expires_at: datetime
    ) -> UUID:
        digest = sha256(token.encode()).hexdigest()
        async with self.database.transaction() as db:
            cur = await db.execute(
                "SELECT neuroroute.provision_guest(%s, %s, %s) AS id",
                (subject, digest, expires_at),
            )
            row = await cur.fetchone()
        if not row or not row.get("id"):
            raise RuntimeError("guest_provisioning_failed")
        return row["id"]

    async def list_conversations(
        self, owner: UUID, *, limit: int = 50
    ) -> list[dict[str, Any]]:
        async with self.database.transaction(owner) as db:
            cur = await db.execute(
                """
                SELECT id, title, summary, context_tokens_used, created_at, updated_at
                FROM neuroroute.conversations
                WHERE owner_id = %s
                ORDER BY updated_at DESC, id DESC
                LIMIT %s
                """,
                (owner, limit),
            )
            return await cur.fetchall()

    async def create_conversation(
        self, owner: UUID, *, title: str = "New conversation"
    ) -> dict[str, Any]:
        cid = uuid4()
        clean_title = title.strip()[:120] or "New conversation"
        async with self.database.transaction(owner) as db:
            cur = await db.execute(
                """
                INSERT INTO neuroroute.conversations (id, owner_id, title)
                VALUES (%s, %s, %s)
                RETURNING id, title, summary, context_tokens_used, created_at, updated_at
                """,
                (cid, owner, clean_title),
            )
            row = await cur.fetchone()
        assert row is not None
        return row

    async def get_conversation(
        self, owner: UUID, conversation_id: UUID
    ) -> dict[str, Any] | None:
        async with self.database.transaction(owner) as db:
            cur = await db.execute(
                """
                SELECT id, title, summary, context_tokens_used, created_at, updated_at
                FROM neuroroute.conversations
                WHERE owner_id = %s AND id = %s
                """,
                (owner, conversation_id),
            )
            return await cur.fetchone()

    async def rename_conversation(
        self, owner: UUID, conversation_id: UUID, title: str
    ) -> dict[str, Any] | None:
        clean_title = title.strip()[:120] or "Untitled conversation"
        async with self.database.transaction(owner) as db:
            cur = await db.execute(
                """
                UPDATE neuroroute.conversations
                SET title = %s, updated_at = now()
                WHERE owner_id = %s AND id = %s
                RETURNING id, title, summary, context_tokens_used, created_at, updated_at
                """,
                (clean_title, owner, conversation_id),
            )
            return await cur.fetchone()

    async def delete_conversation(self, owner: UUID, conversation_id: UUID) -> bool:
        async with self.database.transaction(owner) as db:
            cur = await db.execute(
                "DELETE FROM neuroroute.conversations WHERE owner_id = %s AND id = %s",
                (owner, conversation_id),
            )
            return cur.rowcount > 0

    async def update_conversation_memory(
        self,
        owner: UUID,
        conversation_id: UUID,
        *,
        summary: str | None = None,
        context_tokens_used: int | None = None,
    ) -> None:
        async with self.database.transaction(owner) as db:
            await db.execute(
                """
                UPDATE neuroroute.conversations
                SET summary = coalesce(%s, summary),
                    context_tokens_used = coalesce(%s, context_tokens_used),
                    updated_at = now()
                WHERE owner_id = %s AND id = %s
                """,
                (summary, context_tokens_used, owner, conversation_id),
            )

    async def list_messages(
        self, owner: UUID, conversation_id: UUID, *, limit: int = 100
    ) -> list[dict[str, Any]]:
        async with self.database.transaction(owner) as db:
            cur = await db.execute(
                """
                SELECT id, conversation_id, role, content, attachments, execution_id, metadata, created_at
                FROM neuroroute.messages
                WHERE owner_id = %s AND conversation_id = %s
                ORDER BY created_at ASC, id ASC
                LIMIT %s
                """,
                (owner, conversation_id, limit),
            )
            return await cur.fetchall()

    async def add_message(
        self,
        owner: UUID,
        *,
        conversation_id: UUID,
        role: str,
        content: str,
        attachments: list[dict[str, Any]] | None = None,
        execution_id: UUID | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        mid = uuid4()
        async with self.database.transaction(owner) as db:
            cur = await db.execute(
                """
                INSERT INTO neuroroute.messages
                    (id, conversation_id, owner_id, role, content, attachments, execution_id, metadata)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, conversation_id, role, content, attachments, execution_id, metadata, created_at
                """,
                (
                    mid,
                    conversation_id,
                    owner,
                    role,
                    content,
                    Jsonb(attachments or []),
                    execution_id,
                    Jsonb(metadata or {}),
                ),
            )
            row = await cur.fetchone()
            await db.execute(
                "UPDATE neuroroute.conversations SET updated_at = now() WHERE owner_id = %s AND id = %s",
                (owner, conversation_id),
            )
        assert row is not None
        return row

    async def truncate_messages_from(
        self, owner: UUID, conversation_id: UUID, message_id: UUID
    ) -> bool:
        async with self.database.transaction(owner) as db:
            cur = await db.execute(
                """
                SELECT created_at FROM neuroroute.messages
                WHERE owner_id = %s AND conversation_id = %s AND id = %s
                """,
                (owner, conversation_id, message_id),
            )
            row = await cur.fetchone()
            if row is None:
                return False
            await db.execute(
                """
                DELETE FROM neuroroute.messages
                WHERE owner_id = %s AND conversation_id = %s AND created_at >= %s
                """,
                (owner, conversation_id, row["created_at"]),
            )
            return True

    async def create_execution(
        self,
        owner: UUID,
        *,
        execution_id: UUID,
        conversation_id: UUID | None,
        mode: str,
        task_category: str,
        complexity: str,
        prompt_preview: str,
    ) -> None:
        async with self.database.transaction(owner) as db:
            await db.execute(
                """
                INSERT INTO neuroroute.executions
                    (id, owner_id, conversation_id, status, mode, task_category, complexity, prompt_preview)
                VALUES (%s, %s, %s, 'running', %s, %s, %s, %s)
                """,
                (
                    execution_id,
                    owner,
                    conversation_id,
                    mode,
                    task_category,
                    complexity,
                    prompt_preview[:240],
                ),
            )

    async def finalize_execution(
        self,
        owner: UUID,
        *,
        execution_id: UUID,
        status: str,
        answer_preview: str,
        routing: dict[str, Any],
        graph: dict[str, Any],
        events: list[dict[str, Any]],
        verification: dict[str, Any],
        telemetry: dict[str, Any],
        citations: list[dict[str, Any]],
        tool_results: list[dict[str, Any]],
        escalations: list[dict[str, Any]],
        termination_reason: str | None,
    ) -> None:
        async with self.database.transaction(owner) as db:
            await db.execute(
                """
                UPDATE neuroroute.executions
                SET status = %s,
                    answer_preview = %s,
                    routing = %s,
                    graph = %s,
                    events = %s,
                    verification = %s,
                    telemetry = %s,
                    citations = %s,
                    tool_results = %s,
                    escalations = %s,
                    termination_reason = %s,
                    finished_at = now()
                WHERE owner_id = %s AND id = %s
                """,
                (
                    status,
                    answer_preview[:400],
                    Jsonb(routing),
                    Jsonb(graph),
                    Jsonb(events),
                    Jsonb(verification),
                    Jsonb(telemetry),
                    Jsonb(citations),
                    Jsonb(tool_results),
                    Jsonb(escalations),
                    termination_reason,
                    owner,
                    execution_id,
                ),
            )

    async def get_execution(
        self, owner: UUID, execution_id: UUID
    ) -> dict[str, Any] | None:
        async with self.database.transaction(owner) as db:
            cur = await db.execute(
                """
                SELECT e.id, e.conversation_id, e.status, e.mode, e.task_category, e.complexity,
                       e.prompt_preview, e.answer_preview, e.routing, e.graph, e.events,
                       e.verification, e.telemetry, e.citations, e.tool_results, e.escalations,
                       e.termination_reason, e.created_at, e.finished_at,
                       f.rating AS feedback_rating
                FROM neuroroute.executions e
                LEFT JOIN neuroroute.assistant_feedback f
                    ON f.execution_id = e.id AND f.owner_id = e.owner_id
                WHERE e.owner_id = %s AND e.id = %s
                """,
                (owner, execution_id),
            )
            return await cur.fetchone()

    async def list_executions(
        self,
        owner: UUID,
        *,
        search: str | None = None,
        category: str | None = None,
        model: str | None = None,
        verification_status: str | None = None,
        escalated: bool | None = None,
        created_from: datetime | None = None,
        created_before: datetime | None = None,
        sort_by: str = "recent",
        limit: int = 30,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        order = (
            "coalesce((telemetry->>'total_wall_ms')::double precision, 0) DESC, created_at DESC"
            if sort_by == "duration_desc"
            else "coalesce((telemetry->>'total_wall_ms')::double precision, 0) ASC, created_at DESC"
            if sort_by == "duration_asc"
            else "created_at DESC, id DESC"
        )
        async with self.database.transaction(owner) as db:
            cur = await db.execute(
                f"""
                SELECT id, conversation_id, status, mode, task_category, complexity,
                       prompt_preview, answer_preview,
                       routing->>'selected_component' AS selected_component,
                       routing->>'selected_model' AS selected_model,
                       routing->>'policy_used' AS policy_used,
                       verification->>'status' AS verification_status,
                       (telemetry->>'escalation_count')::int AS escalation_count,
                       (telemetry->>'total_wall_ms')::double precision AS total_wall_ms,
                       (telemetry->>'output_tokens')::int AS output_tokens,
                       termination_reason, created_at, finished_at
                FROM neuroroute.executions
                WHERE owner_id = %s
                  AND (%s::text IS NULL OR task_category = %s)
                  AND (%s::text IS NULL OR verification->>'status' = %s)
                  AND (%s::text IS NULL OR strpos(lower(coalesce(routing->>'selected_model', '')), lower(%s)) > 0)
                  AND (%s::boolean IS NULL OR ((coalesce((telemetry->>'escalation_count')::int, 0) > 0) = %s))
                  AND (%s::timestamptz IS NULL OR created_at >= %s)
                  AND (%s::timestamptz IS NULL OR created_at < %s)
                  AND (%s::text IS NULL OR strpos(lower(prompt_preview || ' ' || answer_preview), lower(%s)) > 0)
                ORDER BY {order}
                LIMIT %s OFFSET %s
                """,
                (
                    owner,
                    category,
                    category,
                    verification_status,
                    verification_status,
                    model,
                    model,
                    escalated,
                    escalated,
                    created_from,
                    created_from,
                    created_before,
                    created_before,
                    search,
                    search,
                    limit,
                    offset,
                ),
            )
            return await cur.fetchall()

    async def save_feedback(
        self,
        owner: UUID,
        *,
        execution_id: UUID,
        rating: str,
        comment: str | None = None,
    ) -> dict[str, Any] | None:
        async with self.database.transaction(owner) as db:
            chk = await db.execute(
                "SELECT id FROM neuroroute.executions WHERE owner_id = %s AND id = %s",
                (owner, execution_id),
            )
            if await chk.fetchone() is None:
                return None
            cur = await db.execute(
                """
                INSERT INTO neuroroute.assistant_feedback (id, owner_id, execution_id, rating, comment)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (owner_id, execution_id)
                DO UPDATE SET rating = EXCLUDED.rating, comment = EXCLUDED.comment
                RETURNING id, execution_id, rating, comment, created_at
                """,
                (
                    uuid4(),
                    owner,
                    execution_id,
                    rating,
                    comment[:500] if comment else None,
                ),
            )
            return await cur.fetchone()

    async def analytics_summary(self, owner: UUID) -> dict[str, Any]:
        async with self.database.transaction(owner) as db:
            cur = await db.execute(
                """
                SELECT status, mode, task_category, complexity,
                       routing->>'policy_used' AS policy_used,
                       routing->>'selected_component' AS selected_component,
                       routing->>'selected_model' AS selected_model,
                       verification->>'status' AS verification_status,
                       (telemetry->>'escalation_count')::int AS escalations,
                       (telemetry->>'total_wall_ms')::double precision AS wall_ms,
                       (telemetry->>'input_tokens')::int AS input_tokens,
                       (telemetry->>'output_tokens')::int AS output_tokens,
                       telemetry->'tools_used' AS tools_used
                FROM neuroroute.executions
                WHERE owner_id = %s
                ORDER BY created_at DESC
                LIMIT 500
                """,
                (owner,),
            )
            rows = await cur.fetchall()
        total = len(rows)
        statuses: dict[str, int] = {}
        categories: dict[str, int] = {}
        complexities: dict[str, int] = {}
        models: dict[str, int] = {}
        policies: dict[str, int] = {}
        verifications: dict[str, int] = {}
        tools: dict[str, int] = {}
        latencies: list[float] = []
        in_tok = 0
        out_tok = 0
        esc_count = 0
        for row in rows:
            statuses[row["status"]] = statuses.get(row["status"], 0) + 1
            categories[row["task_category"]] = (
                categories.get(row["task_category"], 0) + 1
            )
            complexities[row["complexity"]] = complexities.get(row["complexity"], 0) + 1
            if row.get("selected_model"):
                models[row["selected_model"]] = models.get(row["selected_model"], 0) + 1
            if row.get("policy_used"):
                policies[row["policy_used"]] = policies.get(row["policy_used"], 0) + 1
            if row.get("verification_status"):
                verifications[row["verification_status"]] = (
                    verifications.get(row["verification_status"], 0) + 1
                )
            if isinstance(row.get("tools_used"), list):
                for t in row["tools_used"]:
                    tools[str(t)] = tools.get(str(t), 0) + 1
            if isinstance(row.get("wall_ms"), (int, float)):
                latencies.append(float(row["wall_ms"]))
            if isinstance(row.get("input_tokens"), int):
                in_tok += row["input_tokens"]
            if isinstance(row.get("output_tokens"), int):
                out_tok += row["output_tokens"]
            if (row.get("escalations") or 0) > 0:
                esc_count += 1
        latencies.sort()
        mean_ms = sum(latencies) / len(latencies) if latencies else None
        p95_ms = latencies[int(0.95 * (len(latencies) - 1))] if latencies else None
        return {
            "scope": "owner_telemetry",
            "total_executions": total,
            "statuses": statuses,
            "task_categories": categories,
            "complexities": complexities,
            "model_utilization": models,
            "routing_policies": policies,
            "verification_outcomes": verifications,
            "tool_usage": tools,
            "escalation_count": esc_count,
            "escalation_rate": (esc_count / total) if total else 0.0,
            "mean_latency_ms": mean_ms,
            "p95_latency_ms": p95_ms,
            "total_input_tokens": in_tok,
            "total_output_tokens": out_tok,
        }
