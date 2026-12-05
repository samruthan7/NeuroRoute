"""Run a local inference worker and reap it even under repeated cancellation."""

import asyncio
import subprocess
import sys

from backend.app.adapters.contracts import DispatchGate


async def finish_cleanup(task: asyncio.Task) -> None:
    interrupted = False
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            interrupted = True
    task.result()
    if interrupted:
        raise asyncio.CancelledError


async def run_worker(
    module: str, payload: bytes, before_dispatch: DispatchGate | None
) -> tuple[int, bytes]:
    if before_dispatch is not None:
        await before_dispatch()
    launch = asyncio.create_task(
        asyncio.to_thread(
            subprocess.Popen,
            [sys.executable, "-m", module],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    )
    try:
        process = await asyncio.shield(launch)
    except asyncio.CancelledError:

        async def reap_unclaimed() -> None:
            child = await launch
            if child.poll() is None:
                child.kill()
            await asyncio.to_thread(child.communicate)

        await finish_cleanup(asyncio.create_task(reap_unclaimed()))
        raise
    response = asyncio.create_task(asyncio.to_thread(process.communicate, payload))
    try:
        output, _ = await asyncio.shield(response)
    finally:
        if process.poll() is None:
            process.kill()
        await finish_cleanup(response)
    return process.returncode, output
