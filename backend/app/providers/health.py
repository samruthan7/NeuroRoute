"""Per-provider health tracking and circuit breakers."""

from collections import deque
from dataclasses import dataclass, field
from time import monotonic
from typing import Literal

from backend.app.providers.contracts import ProviderHealthSnapshot


@dataclass
class _EntryState:
    provider: str
    model_id: str
    latencies_ms: deque[float] = field(default_factory=lambda: deque(maxlen=20))
    outcomes: deque[bool] = field(default_factory=lambda: deque(maxlen=20))
    consecutive_failures: int = 0
    rate_limit_hits: int = 0
    total_requests: int = 0
    opened_until: float = 0.0
    last_error_code: str | None = None


class ProviderHealthTracker:
    """Tracks recent latency, error rate, rate-limits, and circuit-breaker state."""

    def __init__(
        self, *, failure_threshold: int = 3, open_seconds: float = 30.0
    ) -> None:
        self._entries: dict[str, _EntryState] = {}
        self._failure_threshold = failure_threshold
        self._open_seconds = open_seconds

    def _entry(self, provider: str, model_id: str) -> _EntryState:
        key = f"{provider}:{model_id}"
        entry = self._entries.get(key)
        if entry is None:
            entry = _EntryState(provider=provider, model_id=model_id)
            self._entries[key] = entry
        return entry

    def is_available(self, provider: str, model_id: str) -> bool:
        entry = self._entries.get(f"{provider}:{model_id}")
        if entry is None:
            return True
        return monotonic() >= entry.opened_until

    def circuit_state(
        self, provider: str, model_id: str
    ) -> Literal["closed", "open", "half_open"]:
        entry = self._entries.get(f"{provider}:{model_id}")
        if entry is None:
            return "closed"
        if entry.opened_until > monotonic():
            return "open"
        if entry.consecutive_failures >= self._failure_threshold:
            return "half_open"
        return "closed"

    def record_success(self, provider: str, model_id: str, latency_ms: float) -> None:
        entry = self._entry(provider, model_id)
        entry.total_requests += 1
        entry.consecutive_failures = 0
        entry.opened_until = 0.0
        entry.last_error_code = None
        entry.outcomes.append(True)
        entry.latencies_ms.append(latency_ms)

    def record_failure(
        self, provider: str, model_id: str, error_code: str, *, latency_ms: float = 0.0
    ) -> None:
        entry = self._entry(provider, model_id)
        entry.total_requests += 1
        entry.consecutive_failures += 1
        entry.last_error_code = error_code
        entry.outcomes.append(False)
        if latency_ms > 0:
            entry.latencies_ms.append(latency_ms)
        if error_code == "rate_limited":
            entry.rate_limit_hits += 1
        if entry.consecutive_failures >= self._failure_threshold:
            entry.opened_until = monotonic() + self._open_seconds

    def avg_latency_ms(self, provider: str, model_id: str) -> float | None:
        entry = self._entries.get(f"{provider}:{model_id}")
        if not entry or not entry.latencies_ms:
            return None
        return sum(entry.latencies_ms) / len(entry.latencies_ms)

    def snapshots(self) -> list[ProviderHealthSnapshot]:
        result: list[ProviderHealthSnapshot] = []
        now = monotonic()
        for entry in self._entries.values():
            recent = len(entry.outcomes)
            errors = sum(1 for ok in entry.outcomes if not ok)
            state: Literal["closed", "open", "half_open"] = (
                "open"
                if entry.opened_until > now
                else "half_open"
                if entry.consecutive_failures >= self._failure_threshold
                else "closed"
            )
            result.append(
                ProviderHealthSnapshot(
                    provider=entry.provider,
                    model_id=entry.model_id,
                    circuit_state=state,
                    recent_requests=recent,
                    recent_errors=errors,
                    rate_limit_hits=entry.rate_limit_hits,
                    error_rate=(errors / recent) if recent else 0.0,
                    avg_latency_ms=(
                        sum(entry.latencies_ms) / len(entry.latencies_ms)
                        if entry.latencies_ms
                        else None
                    ),
                    last_latency_ms=(
                        entry.latencies_ms[-1] if entry.latencies_ms else None
                    ),
                    last_error_code=entry.last_error_code,
                    available=now >= entry.opened_until,
                )
            )
        return result
