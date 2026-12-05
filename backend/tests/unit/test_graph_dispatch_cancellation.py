"""Regression coverage for cancellation before provider HTTP dispatch."""

import asyncio

import httpx
import pytest

from backend.app.adapters.ollama import Ollama
from backend.app.config import LocalSettings


@pytest.mark.asyncio
@pytest.mark.parametrize("rejected", [asyncio.CancelledError, TimeoutError])
async def test_rejected_dispatch_gate_does_not_send_http_or_leave_marker(
    tmp_path, rejected
):
    sent = []

    async def transport(request):
        sent.append(request)
        return httpx.Response(200, json={})

    async def cancelled_gate():
        raise rejected

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(transport), base_url="http://127.0.0.1:11434"
    ) as client:
        marker = tmp_path / "inflight"
        ollama = Ollama(LocalSettings(), client, marker)
        with pytest.raises(rejected):
            await ollama.dispatch("/api/generate", {}, cancelled_gate)
        assert sent == []
        assert not marker.exists()


@pytest.mark.asyncio
async def test_dispatch_waiting_at_gate_does_not_send_after_cancel_commit(tmp_path):
    sent = []
    lock = asyncio.Lock()
    terminal = False

    async def transport(request):
        sent.append(request)
        return httpx.Response(200, json={})

    async def admit():
        async with lock:
            if terminal:
                raise asyncio.CancelledError

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(transport), base_url="http://127.0.0.1:11434"
    ) as client:
        marker = tmp_path / "inflight"
        ollama = Ollama(LocalSettings(), client, marker)
        async with lock:
            task = asyncio.create_task(ollama.dispatch("/api/embed", {}, admit))
            await asyncio.sleep(0)
            assert marker.exists()
            terminal = True
        with pytest.raises(asyncio.CancelledError):
            await task
        assert sent == []
        assert not marker.exists()


@pytest.mark.asyncio
async def test_worker_is_reaped_after_two_cancellation_signals(monkeypatch):
    import subprocess
    import threading

    from backend.app.adapters.local_worker import run_worker

    loop = asyncio.get_running_loop()
    launched = asyncio.Event()
    release = threading.Event()
    events = []

    class Process:
        returncode = None

        def poll(self):
            return self.returncode

        def kill(self):
            events.append("killed")
            self.returncode = 1

        def communicate(self, *args):
            events.append("reaped")
            return b"", b""

    def popen(*args, **kwargs):
        process = Process()
        loop.call_soon_threadsafe(launched.set)
        assert release.wait(5)
        return process

    monkeypatch.setattr(subprocess, "Popen", popen)
    worker = asyncio.create_task(run_worker("fixture", b"", None))
    try:
        await asyncio.wait_for(launched.wait(), 2)
        worker.cancel()
        await asyncio.sleep(0)
        worker.cancel()
        await asyncio.sleep(0)
        assert not worker.done()
    finally:
        release.set()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(worker, 3)
    assert events == ["killed", "reaped"]
