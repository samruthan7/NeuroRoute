import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from hashlib import sha256
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from backend.app.config import Settings
from backend.app.persistence.connection import connect_database_async
from backend.app.schemas import NodeResultV1


class Database:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.slots = asyncio.Semaphore(8)

    @asynccontextmanager
    async def transaction(
        self,
        owner: UUID | None = None,
    ) -> AsyncIterator[AsyncConnection[dict[str, Any]]]:
        async with self.slots:
            connection = await connect_database_async(
                self.settings.database_url,
                row_factory=dict_row,
                connect_timeout=5,
                options="-c statement_timeout=5000 -c lock_timeout=3000",
            )
            async with connection:
                if owner is not None:
                    await connection.execute(
                        "SELECT set_config('neuroroute.owner_id', %s, true)",
                        (str(owner),),
                    )
                yield connection

    async def authenticate(self, token: str) -> UUID | None:
        async with self.transaction() as connection:
            cursor = await connection.execute(
                "SELECT neuroroute.authenticate(%s) AS owner",
                (sha256(token.encode()).hexdigest(),),
            )
            row = await cursor.fetchone()
        return row["owner"] if row else None

    async def ready(self) -> bool:
        async with self.transaction() as connection:
            cursor = await connection.execute("""
                SELECT current_user = 'neuroroute_app'
                  AND EXISTS (SELECT 1 FROM pg_catalog.pg_extension WHERE extname = 'vector')
                  AND (SELECT count(*) FROM neuroroute.components) = 4
                  AND NOT EXISTS (SELECT 1 FROM neuroroute.runs) AS ready
            """)
            row = await cursor.fetchone()
        return bool(row and row["ready"])

    async def production_tls_version(self) -> str:
        async with self.transaction() as connection:
            cursor = await connection.execute("""
                SELECT version FROM pg_catalog.pg_stat_ssl
                WHERE pid = pg_backend_pid() AND ssl
            """)
            row = await cursor.fetchone()
            version = row["version"] if row else None
            if connection.pgconn.ssl_in_use and version in ("TLSv1.2", "TLSv1.3"):
                return str(version)
        raise RuntimeError("Production requires TLS on both database connection legs")

    async def create_run(
        self,
        owner: UUID,
        run: UUID,
        key: str,
        fingerprint: str,
        component: str,
        version: str,
        config: str,
        prompt: str | None,
        budget: dict[str, Any],
        routing: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], bool]:
        async with self.transaction(owner) as connection:
            cursor = await connection.execute(
                """
                INSERT INTO neuroroute.runs
                    (id,owner_id,idempotency_key,request_fingerprint,component_id,
                     component_version,configuration_digest,prompt_version,budget,status,routing)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'queued',%s)
                ON CONFLICT (owner_id,idempotency_key) DO NOTHING RETURNING id,status
            """,
                (
                    run,
                    owner,
                    key,
                    fingerprint,
                    component,
                    version,
                    config,
                    prompt,
                    Jsonb(budget),
                    Jsonb([routing]) if routing is not None else None,
                ),
            )
            row = await cursor.fetchone()
            if row:
                await self.event(connection, owner, run, 1, "queued")
                return row, True
            cursor = await connection.execute(
                """
                SELECT id,status,request_fingerprint FROM neuroroute.runs
                WHERE owner_id=%s AND idempotency_key=%s
            """,
                (owner, key),
            )
            row = await cursor.fetchone()
            if row is None:
                raise RuntimeError("Missing idempotent run")
            return row, False

    @staticmethod
    async def event(
        connection: AsyncConnection[dict[str, Any]],
        owner: UUID,
        run: UUID,
        sequence: int,
        status: str,
    ) -> None:
        await connection.execute(
            """
            INSERT INTO neuroroute.run_events (run_id,owner_id,event_sequence,status)
            VALUES (%s,%s,%s,%s)
        """,
            (run, owner, sequence, status),
        )

    async def start(self, owner: UUID, run: UUID) -> None:
        async with self.transaction(owner) as connection:
            await connection.execute(
                """
                UPDATE neuroroute.runs SET status='running', started_at=clock_timestamp()
                WHERE id=%s AND owner_id=%s
            """,
                (run, owner),
            )
            await self.event(connection, owner, run, 2, "running")

    async def finish(
        self,
        owner: UUID,
        run: UUID,
        result: NodeResultV1,
        elapsed_ms: float,
    ) -> None:
        final = result.attempts[-1]
        payload = result.output.model_dump(mode="json") if result.output else None
        async with self.transaction(owner) as connection:
            for number, attempt in enumerate(result.attempts, 1):
                await connection.execute(
                    """
                    INSERT INTO neuroroute.node_attempts
                        (run_id,owner_id,attempt_number,status,error_code,telemetry)
                    VALUES (%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (run_id,attempt_number) DO NOTHING
                """,
                    (
                        run,
                        owner,
                        number,
                        attempt.status,
                        attempt.error_code,
                        Jsonb(attempt.timing.model_dump(mode="json")),
                    ),
                )
            await connection.execute(
                """
                UPDATE neuroroute.runs SET status=%s, result=%s, error_code=%s,
                    finished_at=clock_timestamp(), run_wall_ms=%s WHERE id=%s AND owner_id=%s
            """,
                (
                    final.status,
                    Jsonb(payload),
                    final.error_code,
                    elapsed_ms,
                    run,
                    owner,
                ),
            )
            await connection.execute(
                """
                INSERT INTO neuroroute.run_events (run_id,owner_id,event_sequence,status)
                VALUES (%s,%s,3,%s) ON CONFLICT (run_id,event_sequence) DO NOTHING
            """,
                (run, owner, final.status),
            )

    async def find_run(self, owner: UUID, key: str) -> dict[str, Any] | None:
        async with self.transaction(owner) as connection:
            cursor = await connection.execute(
                "SELECT id,status,request_fingerprint FROM neuroroute.runs WHERE owner_id=%s AND idempotency_key=%s",
                (owner, key),
            )
            return await cursor.fetchone()

    async def route_history(self, owner: UUID, run: UUID) -> dict[str, Any] | None:
        async with self.transaction(owner) as connection:
            cursor = await connection.execute(
                "SELECT id AS run_id,coalesce(routing,'[]'::jsonb) AS decisions FROM neuroroute.runs WHERE id=%s AND owner_id=%s",
                (run, owner),
            )
            return await cursor.fetchone()

    async def add_decision(
        self,
        owner: UUID,
        run: UUID,
        decision: dict[str, Any],
        selected: tuple[str, str, str, str | None] | None = None,
    ) -> None:
        async with self.transaction(owner) as connection:
            if selected is None:
                cursor = await connection.execute(
                    "UPDATE neuroroute.runs SET routing=routing || %s WHERE id=%s AND owner_id=%s AND status='running' AND jsonb_array_length(routing)=1",
                    (Jsonb([decision]), run, owner),
                )
            else:
                cursor = await connection.execute(
                    """
                    UPDATE neuroroute.runs SET routing=routing || %s, component_id=%s,
                        component_version=%s, configuration_digest=%s, prompt_version=%s
                    WHERE id=%s AND owner_id=%s AND status='running' AND jsonb_array_length(routing)=1
                    """,
                    (Jsonb([decision]), *selected, run, owner),
                )
            if cursor.rowcount != 1:
                raise RuntimeError("Routing revision was not persisted")

    async def snapshot(self, owner: UUID, run: UUID) -> dict[str, Any] | None:
        async with self.transaction(owner) as connection:
            cursor = await connection.execute(
                """
                SELECT id,component_id,component_version,configuration_digest,prompt_version,
                    status,result,error_code,created_at,started_at,finished_at,run_wall_ms
                FROM neuroroute.runs WHERE id=%s AND owner_id=%s
            """,
                (run, owner),
            )
            return await cursor.fetchone()

    async def telemetry(self, owner: UUID, run: UUID) -> list[dict[str, Any]] | None:
        async with self.transaction(owner) as connection:
            run_row = await connection.execute(
                "SELECT id FROM neuroroute.runs WHERE id=%s AND owner_id=%s",
                (run, owner),
            )
            if await run_row.fetchone() is None:
                return None
            cursor = await connection.execute(
                """
                SELECT run_id, attempt_number, status, error_code, telemetry
                FROM neuroroute.node_attempts WHERE run_id=%s AND owner_id=%s ORDER BY attempt_number
            """,
                (run, owner),
            )
            return await cursor.fetchall()

    async def recover(self, owner: UUID, runs: list[UUID] | None = None) -> None:
        # A full scan runs once per owner after acquiring the exclusive dispatcher lock.
        async with self.transaction(owner) as connection:
            cursor = await connection.execute(
                """
                UPDATE neuroroute.runs SET status='failed', error_code='dispatcher_interrupted',
                    finished_at=clock_timestamp() WHERE owner_id=%s AND status IN ('queued','running')
                AND (%s::uuid[] IS NULL OR id=ANY(%s::uuid[])) RETURNING id
            """,
                (owner, runs, runs),
            )
            for run in await cursor.fetchall():
                await self.event(connection, owner, run["id"], 3, "failed")
