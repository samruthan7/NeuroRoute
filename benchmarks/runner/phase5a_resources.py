"""Host-wide Windows resource measurements for live benchmark waves."""

import ctypes
import json
import re
import subprocess
import threading
from contextlib import contextmanager
from ctypes import wintypes
from datetime import UTC, datetime
from pathlib import Path

GPU_FIELDS = ("gpu_utilization_percent", "gpu_memory_mib", "gpu_temperature_c")


class MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", wintypes.DWORD),
        ("load", wintypes.DWORD),
        *(
            (name, ctypes.c_uint64)
            for name in (
                "total",
                "available",
                "page",
                "page_available",
                "virtual",
                "virtual_available",
                "virtual_extended_available",
            )
        ),
    ]


def system_times(kernel) -> tuple[int, int] | None:
    idle, system, user = (wintypes.FILETIME() for _ in range(3))
    if not kernel.GetSystemTimes(
        ctypes.byref(idle), ctypes.byref(system), ctypes.byref(user)
    ):
        return None
    values = [(t.dwHighDateTime << 32) | t.dwLowDateTime for t in (idle, system, user)]
    return values[0], values[1] + values[2]


def gpu_sample() -> dict:
    try:
        result = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,memory.used,temperature.gpu",
                "--format=csv,noheader,nounits",
                "--id=0",
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=2,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        values = result.stdout.strip().split(",")
    except (OSError, subprocess.SubprocessError):
        values = []
    return {
        name: int(values[i])
        if i < len(values) and re.fullmatch(r"\s*\d+\s*", values[i])
        else None
        for i, name in enumerate(GPU_FIELDS)
    }


@contextmanager
def monitor(path: Path, interval_seconds: float = 5):
    """Sample a host, with nullable measurements, until the enclosing wave exits."""
    if interval_seconds < 3:
        raise ValueError("Resource sampling interval is too short")
    stop = threading.Event()
    kernel = ctypes.windll.kernel32

    def worker(stream):
        previous = system_times(kernel)
        while not stop.is_set():
            now = datetime.now(UTC).isoformat()
            current = system_times(kernel)
            cpu = None
            if previous and current and current[1] > previous[1]:
                cpu = 100 * (
                    1 - (current[0] - previous[0]) / (current[1] - previous[1])
                )
            previous = current
            memory = MemoryStatus()
            memory.length = ctypes.sizeof(memory)
            used = (
                memory.total - memory.available
                if kernel.GlobalMemoryStatusEx(ctypes.byref(memory))
                else None
            )
            stream.write(
                json.dumps(
                    {
                        "sampled_at_utc": now,
                        "system_cpu_percent": cpu,
                        "system_memory_bytes_used": used,
                        **gpu_sample(),
                    }
                )
                + "\n"
            )
            stream.flush()
            stop.wait(interval_seconds)

    with path.open("x", encoding="utf-8") as stream:
        thread = threading.Thread(target=worker, args=(stream,), daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join()
