"""Process-local admission limits for authenticated expensive requests."""

import math
from datetime import UTC, datetime
from time import monotonic
from uuid import UUID


class DailyQuotaTracker:
    """Process-local UTC-day quota accounting for guest requests and free-tier provider Neurons."""

    def __init__(
        self,
        *,
        per_owner_daily_requests: int = 40,
        global_daily_neurons: int = 9000,
    ) -> None:
        self.day = datetime.now(UTC).date()
        self.per_owner_daily_requests = per_owner_daily_requests
        self.global_daily_neurons = global_daily_neurons
        self.owner_requests: dict[UUID, int] = {}
        self.neurons_used = 0

    def _rollover(self) -> None:
        today = datetime.now(UTC).date()
        if today != self.day:
            self.day = today
            self.owner_requests.clear()
            self.neurons_used = 0

    def check_and_reserve(
        self, owner: UUID, *, estimated_neurons: int = 120
    ) -> str | None:
        self._rollover()
        used = self.owner_requests.get(owner, 0)
        if used >= self.per_owner_daily_requests:
            return "owner_daily_quota_exceeded"
        if self.neurons_used + estimated_neurons > self.global_daily_neurons:
            return "global_daily_quota_exceeded"
        self.owner_requests[owner] = used + 1
        self.neurons_used += max(0, estimated_neurons)
        return None

    def record_usage(self, *, delta_neurons: int) -> None:
        self._rollover()
        self.neurons_used = max(0, self.neurons_used + delta_neurons)

    def snapshot(self) -> dict[str, object]:
        self._rollover()
        remaining = max(0, self.global_daily_neurons - self.neurons_used)
        return {
            "utc_day": self.day.isoformat(),
            "global_neurons_used": self.neurons_used,
            "global_neurons_limit": self.global_daily_neurons,
            "global_neurons_remaining": remaining,
            "per_owner_daily_requests": self.per_owner_daily_requests,
        }


class WriteLimit:
    def __init__(self, *, per_owner_rpm: int = 12, global_rpm: int = 24) -> None:
        self.window = -1
        self.total = 0
        self.owners: dict[UUID, int] = {}
        self.per_owner_rpm = per_owner_rpm
        self.global_rpm = global_rpm

    def retry_after(self, owner: UUID) -> int | None:
        now = monotonic()
        window = int(now // 60)
        if self.window != window:
            self.window = window
            self.total = 0
            self.owners.clear()
        count = self.owners.get(owner, 0)
        if count >= self.per_owner_rpm or self.total >= self.global_rpm:
            return math.ceil((window + 1) * 60 - now)
        self.owners[owner] = count + 1
        self.total += 1
        return None


class GuestProvisionLimit:
    """Rate limit anonymous guest session creation."""

    def __init__(self, *, per_minute: int = 20) -> None:
        self.window = -1
        self.count = 0
        self.per_minute = per_minute

    def retry_after(self) -> int | None:
        now = monotonic()
        window = int(now // 60)
        if self.window != window:
            self.window = window
            self.count = 0
        if self.count >= self.per_minute:
            return math.ceil((window + 1) * 60 - now)
        self.count += 1
        return None
