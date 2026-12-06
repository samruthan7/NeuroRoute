import asyncio
import json
from datetime import UTC, datetime
from time import perf_counter

from backend.app.adapters.contracts import ExecutionContext
from backend.app.adapters.local_worker import run_worker
from backend.app.schemas import (
    Attempt,
    AttemptStatus,
    ErrorCode,
    NodeResultV1,
    SymbolicInput,
    SymbolicOutput,
    Timing,
)


class Symbolic:
    def __init__(self) -> None:
        self.permit = asyncio.Semaphore(2)

    async def execute(
        self, value: SymbolicInput, context: ExecutionContext
    ) -> NodeResultV1:
        start, clock = datetime.now(UTC), perf_counter()
        queue_ms = None
        output = None
        error: ErrorCode | None = None
        try:
            async with asyncio.timeout_at(context.deadline):
                async with self.permit:
                    queue_ms = (perf_counter() - clock) * 1000
                    async with asyncio.timeout(15):
                        returncode, stdout = await run_worker(
                            "backend.app.adapters.symbolic_worker",
                            value.model_dump_json().encode(),
                            context.before_dispatch,
                        )
                        if returncode != 0:
                            error = "internal_error"
                        else:
                            reply = json.loads(stdout)
                            if reply.get("error") == "invalid_expression":
                                error = "invalid_expression"
                            elif reply.get("error") == "resource_limit":
                                error = "resource_limit"
                            else:
                                output = SymbolicOutput.model_validate(reply)
        except TimeoutError:
            error = "deadline"
        except asyncio.CancelledError:
            error = "cancelled"
        except (ValueError, OSError):
            error = "internal_error"
        status: AttemptStatus = (
            "cancelled" if error == "cancelled" else "failed" if error else "completed"
        )
        wall = (perf_counter() - clock) * 1000
        return NodeResultV1(
            output=output,
            attempts=[
                Attempt(
                    status=status,
                    error_code=error,
                    timing=Timing(
                        started_at=start,
                        finished_at=datetime.now(UTC),
                        wall_ms=wall,
                        queue_ms=wall if queue_ms is None else queue_ms,
                        missing_reason="provider_metrics_inapplicable",
                        timeout_count=int(error == "deadline"),
                    ),
                )
            ],
        )
