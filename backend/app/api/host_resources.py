"""Demand-driven host measurements, shared across authenticated workspaces."""

import asyncio
import ctypes
import subprocess
from datetime import UTC, datetime
from time import monotonic, sleep
from typing import Literal

from backend.app.schemas import Contract
from benchmarks.runner.phase5a_resources import GPU_FIELDS, MemoryStatus, system_times


class HostResources(Contract):
    scope: Literal["host"] = "host"
    sampled_at: datetime
    cpu_percent: float | None = None
    ram_percent: float | None = None
    ram_available_bytes: int | None = None
    gpu_utilization_percent: int | None = None
    gpu_memory_mib: int | None = None
    gpu_memory_total_mib: int | None = None
    gpu_memory_percent: float | None = None
    gpu_temperature_c: int | None = None


def sample_gpu() -> dict[str, int]:
    try:
        reading = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,memory.used,temperature.gpu,memory.total",
                "--format=csv,noheader,nounits",
                "--id=0",
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=2,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return {}
    return {
        name: int(value)
        for name, value in zip(
            (*GPU_FIELDS, "gpu_memory_total_mib"),
            (item.strip() for item in reading.stdout.strip().split(",")),
            strict=False,
        )
        if value.isascii() and value.isdecimal()
    }


def sample_host() -> HostResources:
    metrics = {}
    if hasattr(ctypes, "windll"):
        kernel = ctypes.windll.kernel32
        before = system_times(kernel)
        sleep(0.2)
        after = system_times(kernel)
        if before and after and after[1] > before[1]:
            cpu = 100 * (1 - (after[0] - before[0]) / (after[1] - before[1]))
            if 0 <= cpu <= 100:
                metrics["cpu_percent"] = cpu
        memory = MemoryStatus()
        memory.length = ctypes.sizeof(memory)
        if kernel.GlobalMemoryStatusEx(ctypes.byref(memory)):
            metrics.update(
                ram_percent=memory.load, ram_available_bytes=memory.available
            )
    sampled_at = datetime.now(UTC)
    gpu = sample_gpu()
    used = gpu.get("gpu_memory_mib")
    total = gpu.get("gpu_memory_total_mib")
    return HostResources(
        sampled_at=sampled_at,
        gpu_memory_percent=100 * used / total if used is not None and total else None,
        **metrics,
        **gpu,
    )


class HostResourceCache:
    def __init__(self) -> None:
        self.latest: HostResources | None = None
        self.expires = 0.0
        self.pending: asyncio.Task[HostResources] | None = None

    async def _refresh(self) -> HostResources:
        self.latest = await asyncio.to_thread(sample_host)
        self.expires = monotonic() + 15
        return self.latest

    async def read(self) -> HostResources:
        if self.latest is not None and monotonic() < self.expires:
            return self.latest
        if self.pending is None or self.pending.done():
            self.pending = asyncio.create_task(self._refresh())
        return await asyncio.shield(self.pending)
