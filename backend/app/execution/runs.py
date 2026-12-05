import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from hashlib import sha256
from time import perf_counter
from uuid import UUID

from pydantic import ValidationError

from backend.app.adapters.contracts import Component, ExecutionContext
from backend.app.adapters.ollama import PROMPT_VERSION, Ollama
from backend.app.persistence.database import Database
from backend.app.schemas import (
    Attempt,
    Contract,
    ErrorCode,
    NodeResultV1,
    RunRequestV1,
    Timing,
)

logger = logging.getLogger("neuroroute")


def digest(model: object) -> str:
    return sha256(
        json.dumps(model, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class Runs:
    def __init__(self, database: Database, ollama: Ollama) -> None:
        self.database = database
        self.ollama = ollama
        self.jobs: set[asyncio.Task[None]] = set()
        self.recovered: set[UUID] = set()
        self.stranded: dict[UUID, set[UUID]] = {}
        self.lock = asyncio.Lock()
        self.dispatch_lock = asyncio.Lock()
        self.ollama_waiters = 0
        self.closing = False

    def configuration(self, component: Component, tokens: int) -> str:
        return digest(
            {
                "component": component.id,
                "version": component.version,
                "model": component.model,
                "options": self.ollama.options(tokens)
                if component.capability == "generation"
                else {},
                "prompt": PROMPT_VERSION
                if component.capability == "generation"
                else None,
            }
        )

    async def recover(self, owner: UUID) -> None:
        if owner not in self.recovered:
            await self.database.recover(owner)
            self.recovered.add(owner)
        elif owner in self.stranded:
            await self.database.recover(owner, list(self.stranded[owner]))
            del self.stranded[owner]

    async def execute(
        self,
        owner: UUID,
        run: UUID,
        request: RunRequestV1,
        value: Contract,
        component: Component[Contract],
        accepted: float,
        start: float,
        request_id: str,
        revalidate: Callable[
            [float], Awaitable[tuple[Component[Contract], Contract] | None]
        ]
        | None = None,
    ) -> None:
        try:
            db_started = perf_counter()
            await self.database.start(owner, run)
            db_start_ms = (perf_counter() - db_started) * 1000
            context = ExecutionContext(
                accepted + request.budget.deadline_seconds,
                request.budget,
                max_attempts=1 if revalidate else 2,
            )
            started_at = datetime.now(UTC)
            clock = perf_counter()
            failure: ErrorCode | None = None
            queue_ms = None
            try:
                async with AsyncExitStack() as stack:
                    if component.resource == "ollama":
                        self.ollama_waiters += 1
                        try:
                            async with asyncio.timeout_at(context.deadline):
                                await stack.enter_async_context(self.dispatch_lock)
                                pending = self.ollama.inflight
                                if pending is not None and not pending.done():
                                    await asyncio.wait({pending})
                        finally:
                            self.ollama_waiters -= 1
                        queue_ms = (perf_counter() - clock) * 1000
                    if revalidate:
                        async with asyncio.timeout_at(context.deadline):
                            revised = await revalidate(context.deadline)
                            if revised is None:
                                failure = "route_infeasible"
                            else:
                                component, value = revised
                    if (
                        failure is None
                        and asyncio.get_running_loop().time() >= context.deadline
                    ):
                        failure = "deadline"
                    if failure is None:
                        result = await component.execute(value, context)
                        if queue_ms is not None:
                            timing = result.attempts[0].timing
                            timing.queue_ms = queue_ms + (timing.queue_ms or 0)
                    if (
                        asyncio.get_running_loop().time() >= context.deadline
                        and failure is None
                        and result.output is not None
                    ):
                        failure = "deadline"
                if failure is None and result.output is not None:
                    component.output_schema.model_validate(result.output)
            except TimeoutError:
                failure = "deadline"
                if queue_ms is None and component.resource == "ollama":
                    queue_ms = (perf_counter() - clock) * 1000
            except asyncio.CancelledError:
                failure = "cancelled"
            except (OSError, ValidationError):
                failure = "internal_error"
            if failure is not None:
                result = NodeResultV1(
                    attempts=[
                        Attempt(
                            status="cancelled" if failure == "cancelled" else "failed",
                            error_code=failure,
                            timing=Timing(
                                started_at=started_at,
                                finished_at=datetime.now(UTC),
                                wall_ms=(perf_counter() - clock) * 1000,
                                queue_ms=queue_ms,
                                timeout_count=int(failure == "deadline"),
                                missing_reason="adapter_did_not_complete",
                            ),
                        )
                    ]
                )
            result.attempts[0].timing.database_start_ms = db_start_ms
            elapsed_ms = (perf_counter() - start) * 1000
            # A repeat uses the same attempt/event identities if the commit outcome is ambiguous.
            finish_started = perf_counter()
            for index in range(2):
                try:
                    await self.database.finish(owner, run, result, elapsed_ms)
                    break
                except Exception:
                    if index:
                        raise
            logger.info(
                json.dumps(
                    {
                        "event": "run_finished",
                        "database_finish_ms": (perf_counter() - finish_started) * 1000,
                        "run_id": str(run),
                        "status": result.attempts[-1].status,
                        "component": component.id,
                        "request_id": request_id,
                    }
                )
            )
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - isolate background jobs and keep logs sanitized
            logger.error(
                json.dumps(
                    {
                        "event": "run_persistence_failed",
                        "run_id": str(run),
                        "request_id": request_id,
                    }
                )
            )
            async with self.lock:
                self.stranded.setdefault(owner, set()).add(run)

    async def close(self) -> None:
        async with self.lock:
            self.closing = True
            jobs = set(self.jobs)
            for job in jobs:
                job.cancel()
        if jobs:
            await asyncio.gather(*jobs, return_exceptions=True)
