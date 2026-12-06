"""Process-local admission limits for authenticated expensive requests."""

import math
from datetime import UTC, datetime
from time import monotonic
from uuid import UUID


class DailyQuotaTracker:
    """UTC-day quota accounting backed atomically by PostgreSQL when configured."""

    def __init__(
        self,
        *,
        per_owner_daily_requests: int = 40,
        global_daily_neurons: int = 9000,
        database: object | None = None,
    ) -> None:
        self.day = datetime.now(UTC).date()
        self.per_owner_daily_requests = per_owner_daily_requests
        self.global_daily_neurons = global_daily_neurons
        self.database = database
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

    async def reserve(self, owner: UUID, *, estimated_neurons: int = 120) -> str | None:
        if self.database is None:
            return self.check_and_reserve(owner, estimated_neurons=estimated_neurons)
        today = datetime.now(UTC).date()
        async with self.database.transaction(owner) as db:  # type: ignore[attr-defined]
            cur = await db.execute(
                "SELECT neuroroute.reserve_daily_quota(%s, %s, %s, %s, %s) AS reason",
                (
                    owner,
                    today,
                    self.per_owner_daily_requests,
                    self.global_daily_neurons,
                    max(0, estimated_neurons),
                ),
            )
            row = await cur.fetchone()
        reason = row["reason"] if row else None
        if reason is None:
            self._rollover()
            self.owner_requests[owner] = self.owner_requests.get(owner, 0) + 1
            self.neurons_used += max(0, estimated_neurons)
        return str(reason) if reason is not None else None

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
            "durable": self.database is not None,
        }

    async def async_snapshot(self) -> dict[str, object]:
        if self.database is None:
            return self.snapshot()
        today = datetime.now(UTC).date()
        try:
            async with self.database.transaction() as db:  # type: ignore[attr-defined]
                cur = await db.execute(
                    "SELECT neurons_used, request_count FROM neuroroute.read_daily_quota_snapshot(%s)",
                    (today,),
                )
                row = await cur.fetchone()
            if row is not None:
                self._rollover()
                self.neurons_used = int(row["neurons_used"] or 0)
        except Exception as exc:  # noqa: BLE001
            import logging

            logging.getLogger(__name__).warning(
                "Durable quota snapshot fallback (%s)", type(exc).__name__
            )
        return self.snapshot()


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
