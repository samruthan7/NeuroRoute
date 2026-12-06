"""Owner-scoped graph journal and exact vector search."""

import re
from datetime import datetime
from hashlib import sha256
from math import isfinite
from uuid import UUID, uuid4

from psycopg import sql
from psycopg.types.json import Jsonb

from backend.app.adapters.contracts import DispatchGate
from backend.app.execution.dag import Graph
from backend.app.persistence.database import Database


class InactiveGraph(Exception):
    """A terminal journal transition won the race."""


def embedding_space_id(provider: str, model_name: str, dimensions: int = 384) -> str:
    """Return a canonical, versioned embedding-space identifier."""
    prov_slug = re.sub(r"[^a-z0-9]+", "-", provider.lower()).strip("-") or "unknown"
    model_slug = re.sub(r"[^a-z0-9]+", "-", model_name.lower()).strip("-") or "default"
    return f"{prov_slug}:{model_slug}:d{dimensions}"


class GraphStore:
    def __init__(self, database: Database):
        self.database = database

    async def create(
        self, graph: Graph, key: str, routing: dict, expires: datetime | None = None
    ) -> bool:
        async with self.database.transaction(graph.owner_id) as db:
            result = await db.execute(
                """
                INSERT INTO neuroroute.graphs (id, owner_id, request_key, definition, routing)
                VALUES (%s,%s,%s,%s,%s) ON CONFLICT (owner_id, request_key) DO NOTHING
            """,
                (
                    graph.id,
                    graph.owner_id,
                    key,
                    Jsonb(graph.model_dump(mode="json")),
                    Jsonb(routing),
                ),
            )
            if result.rowcount != 1:
                return False
            for index, kind in enumerate(("graph.created", "graph.validated"), 1):
                await db.execute(
                    """
                    INSERT INTO neuroroute.graph_events (graph_id, owner_id, sequence, kind, payload)
                    VALUES (%s,%s,%s,%s,%s)
                """,
                    (
                        graph.id,
                        graph.owner_id,
                        index,
                        kind,
                        Jsonb(
                            {"expires": expires.isoformat()}
                            if expires and index == 1
                            else {}
                        ),
                    ),
                )
            await db.execute(
                "UPDATE neuroroute.graphs SET event_cursor=2 WHERE id=%s", (graph.id,)
            )
            return True

    async def find(
        self, owner: UUID, *, graph_id: UUID | None = None, key: str | None = None
    ) -> dict | None:
        async with self.database.transaction(owner) as db:
            rows = await db.execute(
                """
                SELECT id, definition, status, routing, event_cursor FROM neuroroute.graphs
                WHERE owner_id=%s AND (id=%s OR request_key=%s)
            """,
                (owner, graph_id, key),
            )
            return await rows.fetchone()

    async def record(
        self, graph: Graph, kind: str, node: str | None, payload: dict
    ) -> None:
        status = kind.removeprefix("graph.") if kind.startswith("graph.") else None
        if status == "started":
            status = "running"
        elif status == "recovered":
            status = None
        async with self.database.transaction(graph.owner_id) as db:
            result = await db.execute(
                """
                UPDATE neuroroute.graphs SET event_cursor=event_cursor+1, status=coalesce(%s,status)
                WHERE id=%s AND owner_id=%s AND status IN ('queued','running') RETURNING event_cursor
            """,
                (status, graph.id, graph.owner_id),
            )
            row = await result.fetchone()
            if row is None:
                raise InactiveGraph
            await db.execute(
                """
                INSERT INTO neuroroute.graph_events (graph_id,owner_id,sequence,kind,node_id,payload)
                VALUES (%s,%s,%s,%s,%s,%s)
            """,
                (
                    graph.id,
                    graph.owner_id,
                    row["event_cursor"],
                    kind,
                    node,
                    Jsonb(payload),
                ),
            )

    async def revise(
        self,
        graph: Graph,
        cursor: int,
        key: str,
        request: dict,
        retained: set[str],
        *,
        automatic: bool = False,
    ) -> bool:
        async with self.database.transaction(graph.owner_id) as db:
            result = await db.execute(
                """UPDATE neuroroute.graphs SET status='queued', event_cursor=event_cursor+%s
                   WHERE id=%s AND owner_id=%s AND event_cursor=%s AND status = ANY(%s)
                     AND (NOT %s OR NOT EXISTS (
                         SELECT 1 FROM neuroroute.graph_events
                         WHERE graph_id=%s AND owner_id=%s AND kind='graph.revised'
                     ))
                   RETURNING event_cursor""",
                (
                    2 if automatic else 1,
                    graph.id,
                    graph.owner_id,
                    cursor,
                    ["running"] if automatic else ["completed", "failed"],
                    automatic,
                    graph.id,
                    graph.owner_id,
                ),
            )
            row = await result.fetchone()
            if row is None:
                return False
            if automatic:
                await db.execute(
                    """INSERT INTO neuroroute.graph_events (graph_id,owner_id,sequence,kind,payload)
                       VALUES (%s,%s,%s,'escalation.requested',%s)""",
                    (graph.id, graph.owner_id, row["event_cursor"] - 1, Jsonb(request)),
                )
            await db.execute(
                """INSERT INTO neuroroute.graph_events (graph_id,owner_id,sequence,kind,payload)
                   VALUES (%s,%s,%s,'graph.revised',%s)""",
                (
                    graph.id,
                    graph.owner_id,
                    row["event_cursor"],
                    Jsonb(
                        {
                            "definition": graph.model_dump(mode="json"),
                            "key": key,
                            "request": request,
                            "retained": sorted(retained),
                        }
                    ),
                ),
            )
            return True

    async def cancel(self, owner: UUID, graph_id: UUID) -> tuple[str | None, bool]:
        async with self.database.transaction(owner) as db:
            rows = await db.execute(
                """SELECT status, event_cursor FROM neuroroute.graphs
                   WHERE id=%s AND owner_id=%s FOR UPDATE""",
                (graph_id, owner),
            )
            row = await rows.fetchone()
            if row is None or row["status"] not in ("queued", "running"):
                return (row["status"] if row else None), False
            cursor = row["event_cursor"] + 1
            await db.execute(
                """INSERT INTO neuroroute.graph_events
                   (graph_id,owner_id,sequence,kind,payload)
                   VALUES (%s,%s,%s,'graph.cancelled',%s)""",
                (
                    graph_id,
                    owner,
                    cursor,
                    Jsonb(
                        {
                            "reason": "owner_request",
                            "external_termination_confirmed": False,
                        }
                    ),
                ),
            )
            await db.execute(
                "UPDATE neuroroute.graphs SET status='cancelled', event_cursor=%s WHERE id=%s",
                (cursor, graph_id),
            )
            return "cancelled", True

    async def events(self, owner: UUID, graph_id: UUID, after: int = 0) -> list[dict]:
        async with self.database.transaction(owner) as db:
            result = await db.execute(
                """
                SELECT sequence,kind,node_id,payload,created_at
                FROM neuroroute.graph_events WHERE owner_id=%s AND graph_id=%s AND sequence>%s
                ORDER BY sequence LIMIT 128
            """,
                (owner, graph_id, after),
            )
            return await result.fetchall()

    async def has_document(self, owner: UUID, document: UUID) -> bool:
        async with self.database.transaction(owner) as db:
            result = await db.execute(
                "SELECT id FROM neuroroute.evidence_documents WHERE owner_id=%s AND id=%s",
                (owner, document),
            )
            return await result.fetchone() is not None

    async def list_documents(self, owner: UUID) -> list[dict]:
        async with self.database.transaction(owner) as db:
            rows = await db.execute(
                """
                SELECT d.id, d.source, count(c.id)::int AS chunks,
                       max(c.model_digest) AS embedding_space
                FROM neuroroute.evidence_documents d
                LEFT JOIN neuroroute.evidence_chunks c
                    ON c.document_id = d.id AND c.owner_id = d.owner_id
                WHERE d.owner_id = %s
                GROUP BY d.id, d.source
                ORDER BY d.source, d.id
                """,
                (owner,),
            )
            return await rows.fetchall()

    async def list_document_chunks(self, owner: UUID, document: UUID) -> list[dict]:
        async with self.database.transaction(owner) as db:
            rows = await db.execute(
                """
                SELECT id, ordinal, content, model_digest
                FROM neuroroute.evidence_chunks
                WHERE owner_id = %s AND document_id = %s
                ORDER BY ordinal
                """,
                (owner, document),
            )
            return await rows.fetchall()

    async def update_document_embeddings(
        self,
        owner: UUID,
        document: UUID,
        vectors: list[list[float]],
        model: str,
        model_digest: str,
    ) -> int:
        chunks = await self.list_document_chunks(owner, document)
        if not chunks or len(chunks) != len(vectors):
            raise ValueError("embedding_count")
        async with self.database.transaction(owner) as db:
            for chunk, vec in zip(chunks, vectors, strict=True):
                await db.execute(
                    """
                    UPDATE neuroroute.evidence_chunks
                    SET model = %s, model_digest = %s, embedding = %s
                    WHERE owner_id = %s AND id = %s
                    """,
                    (model, model_digest, vector_text(vec), owner, chunk["id"]),
                )
        return len(chunks)

    async def delete_document(self, owner: UUID, document: UUID) -> bool:
        async with self.database.transaction(owner) as db:
            await db.execute(
                "DELETE FROM neuroroute.evidence_chunks WHERE owner_id=%s AND document_id=%s",
                (owner, document),
            )
            res = await db.execute(
                "DELETE FROM neuroroute.evidence_documents WHERE owner_id=%s AND id=%s",
                (owner, document),
            )
            return res.rowcount > 0

    async def ingest(
        self,
        owner: UUID,
        source: str,
        content: str,
        chunks: list[str],
        vectors: list[list[float]] | None,
        model: str,
        model_digest: str,
    ) -> UUID:
        document = uuid4()
        if vectors is not None and len(chunks) != len(vectors):
            raise ValueError("embedding_count")
        async with self.database.transaction(owner) as db:
            await db.execute(
                """
                INSERT INTO neuroroute.evidence_documents (id,owner_id,source,content_hash) VALUES (%s,%s,%s,%s)
            """,
                (document, owner, source, content_hash(content)),
            )
            for ordinal, chunk in enumerate(chunks):
                vec = vector_text(vectors[ordinal]) if vectors is not None else None
                await db.execute(
                    """
                    INSERT INTO neuroroute.evidence_chunks
                    (id,owner_id,document_id,ordinal,content,content_hash,model,model_digest,embedding)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                    (
                        uuid4(),
                        owner,
                        document,
                        ordinal,
                        chunk,
                        content_hash(chunk),
                        model,
                        model_digest,
                        vec,
                    ),
                )
        return document

    async def retrieve_lexical(
        self,
        owner: UUID,
        documents: tuple[UUID, ...],
        query: str,
        *,
        excluded_hashes: tuple[str, ...] = (),
    ) -> list[dict]:
        if not documents:
            return []
        terms = [w.lower() for w in query.split() if len(w) >= 3][:8]
        async with self.database.transaction(owner) as db:
            rows = await db.execute(
                """
                SELECT d.id::text AS document_id, c.id::text AS chunk_id, d.source, c.content,
                       c.content_hash, c.ordinal, c.model, c.model_digest
                FROM neuroroute.evidence_chunks c
                JOIN neuroroute.evidence_documents d
                    ON (d.id, d.owner_id) = (c.document_id, c.owner_id)
                WHERE c.owner_id = %s AND c.document_id = ANY(%s)
                  AND NOT (c.content_hash = ANY(%s))
                ORDER BY c.ordinal
                LIMIT 64
                """,
                (owner, list(documents), list(excluded_hashes)),
            )
            fetched = await rows.fetchall()
        scored = []
        for row in fetched:
            lower = str(row["content"]).lower()
            hits = sum(1 for t in terms if t in lower)
            scored.append((hits, -int(row["ordinal"]), row))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in scored[:3]]

    async def retrieve(
        self,
        owner: UUID,
        document: UUID | None,
        vector: list[float],
        *,
        excluded_hashes: tuple[str, ...] = (),
        model_digest: str | None = None,
        before_dispatch: DispatchGate | None = None,
    ) -> list[dict]:
        async with self.database.transaction(owner) as db:
            extension = await db.execute("""
                SELECT n.nspname AS namespace FROM pg_catalog.pg_extension e
                JOIN pg_catalog.pg_namespace n ON n.oid=e.extnamespace WHERE e.extname='vector'
            """)
            schema = sql.Identifier((await extension.fetchone())["namespace"])
            if before_dispatch is not None:
                await before_dispatch()
            space_clause = (
                sql.SQL(" AND c.model_digest = %s")
                if model_digest is not None
                else sql.SQL("")
            )
            params: list[object] = [
                vector_text(vector),
                owner,
                document,
                list(excluded_hashes),
            ]
            if model_digest is not None:
                params.append(model_digest)
            result = await db.execute(
                sql.SQL("""
                SELECT d.id::text AS document_id, c.id::text AS chunk_id, d.source, c.content,
                       c.content_hash, c.ordinal, c.model, c.model_digest,
                       c.embedding OPERATOR({schema}.<=>) %s::{schema}.vector AS cosine_distance
                FROM neuroroute.evidence_chunks c JOIN neuroroute.evidence_documents d
                    ON (d.id,d.owner_id)=(c.document_id,c.owner_id)
                WHERE c.owner_id=%s AND c.document_id=%s AND c.embedding IS NOT NULL
                  AND NOT (c.content_hash = ANY(%s)){space_clause}
                ORDER BY cosine_distance, c.ordinal LIMIT 3
            """).format(schema=schema, space_clause=space_clause),
                tuple(params),
            )
            chunks = await result.fetchall()
            for chunk in chunks:
                distance = chunk.pop("cosine_distance")
                chunk["similarity"] = (
                    1 - distance
                    if distance is not None and isfinite(distance)
                    else None
                )
            return chunks


def content_hash(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def vector_text(vector: list[float]) -> str:
    if (
        len(vector) != 384
        or not all(isfinite(value) for value in vector)
        or not any(vector)
    ):
        raise ValueError("invalid_embedding")
    return "[" + ",".join(map(str, vector)) + "]"
