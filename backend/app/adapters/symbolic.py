import asyncio
import json
import subprocess
import sys
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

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
    def __init__(self, *, persistent: bool = False) -> None:
        self.persistent = persistent
        self.permit = asyncio.Semaphore(1 if persistent else 2)
        self._proc: subprocess.Popen[bytes] | None = None

    def _kill_proc(self) -> None:
        if self._proc is not None:
            if self._proc.poll() is None:
                self._proc.kill()
                self._proc.wait(timeout=2)
            self._proc = None

    def _roundtrip_persistent(self, payload: bytes) -> tuple[int, bytes]:
        if self._proc is None or self._proc.poll() is not None:
            self._proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "backend.app.adapters.symbolic_worker",
                    "--loop",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        assert self._proc.stdin is not None and self._proc.stdout is not None
        self._proc.stdin.write(payload.replace(b"\n", b" ") + b"\n")
        self._proc.stdin.flush()
        line = self._proc.stdout.readline()
        if not line:
            self._kill_proc()
            return 1, b""
        return 0, line

    async def _execute_worker(
        self, payload: bytes, before_dispatch: Any
    ) -> tuple[int, bytes]:
        if not self.persistent:
            return await run_worker(
                "backend.app.adapters.symbolic_worker", payload, before_dispatch
            )
        if before_dispatch is not None:
            await before_dispatch()
        timeout = 25.0 if (self._proc is None or self._proc.poll() is not None) else 6.0
        try:
            async with asyncio.timeout(timeout):
                return await asyncio.to_thread(self._roundtrip_persistent, payload)
        except BaseException:
            self._kill_proc()
            raise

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
                    returncode, stdout = await self._execute_worker(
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
