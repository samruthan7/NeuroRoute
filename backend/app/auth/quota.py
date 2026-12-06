"""Process-local admission limits for authenticated expensive requests."""

import logging
import math
from dataclasses import dataclass
from datetime import UTC, date, datetime
from time import monotonic
from uuid import UUID

_MODEL_NEURON_ESTIMATES: dict[str, int] = {
    "cloud-fast-cf": 90,
    "cloud-strong-cf": 240,
    "cloud-vision-cf": 220,
    "cloud-audio-cf": 120,
    "cloud-embed-cf": 20,
}


def estimate_neurons_for_call(
    provider: str, component_id: str, modality: str = "text"
) -> int:
    """Conservative pre-call Neuron reservation estimate (0 for non-Cloudflare providers)."""
    if provider != "cloudflare":
        return 0
    if component_id in _MODEL_NEURON_ESTIMATES:
        return _MODEL_NEURON_ESTIMATES[component_id]
    if modality == "embedding":
        return 20
    if modality == "audio":
        return 120
    if modality == "vision":
        return 220
    return 120


def estimate_actual_neurons(
    provider: str,
    component_id: str,
    input_tokens: int | None,
    output_tokens: int | None,
) -> int | None:
    """Estimate actual Cloudflare Neurons from observed token counts when available."""
    if provider != "cloudflare":
        return 0
    if input_tokens is None and output_tokens is None:
        return None
    total_tokens = max(0, input_tokens or 0) + max(0, output_tokens or 0)
    if total_tokens <= 0:
        return None
    if "strong" in component_id or "70b" in component_id:
        return max(10, math.ceil(total_tokens / 4))
    return max(5, math.ceil(total_tokens / 10))


@dataclass
class NeuronReservation:
    """Single-settlement reservation preventing double refunds or duplicate accounting."""

    tracker: "DailyQuotaTracker"
    day: date
    reserved: int
    actual: int | None = None
    settled: bool = False

    async def reconcile(self, actual_neurons: int | None) -> None:
        if self.settled:
            return
        self.settled = True
        if actual_neurons is None:
            self.actual = None
            return
        bounded_actual = max(0, actual_neurons)
        self.actual = bounded_actual
        await self.tracker._reconcile_neurons(self.day, self.reserved, bounded_actual)

    async def release(self) -> None:
        if self.settled:
            return
        self.settled = True
        self.actual = 0
        await self.tracker._reconcile_neurons(self.day, self.reserved, 0)


class DailyQuotaTracker:
    """UTC-day quota accounting separating per-guest requests from atomic Neuron reservations."""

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

    async def reserve_guest_request(self, owner: UUID) -> str | None:
        """Admit a guest request against per-owner daily limits without charging Neurons."""
        self._rollover()
        if self.database is None:
            used = self.owner_requests.get(owner, 0)
            if used >= self.per_owner_daily_requests:
                return "owner_daily_quota_exceeded"
            self.owner_requests[owner] = used + 1
            return None
        today = datetime.now(UTC).date()
        async with self.database.transaction(owner) as db:  # type: ignore[attr-defined]
            cur = await db.execute(
                "SELECT neuroroute.reserve_guest_request(%s, %s, %s) AS reason",
                (owner, today, self.per_owner_daily_requests),
            )
            row = await cur.fetchone()
        reason = row["reason"] if row else None
        if reason is None:
            self.owner_requests[owner] = self.owner_requests.get(owner, 0) + 1
        return str(reason) if reason is not None else None

    async def reserve_neurons(
        self, provider: str, component_id: str, modality: str = "text"
    ) -> NeuronReservation | None:
        """Reserve conservative Neurons immediately before an actual provider call."""
        self._rollover()
        today = self.day
        amount = estimate_neurons_for_call(provider, component_id, modality)
        if amount == 0:
            return NeuronReservation(
                tracker=self, day=today, reserved=0, actual=0, settled=True
            )
        if self.database is None:
            if self.neurons_used + amount > self.global_daily_neurons:
                return None
            self.neurons_used += amount
            return NeuronReservation(tracker=self, day=today, reserved=amount)
        async with self.database.transaction() as db:  # type: ignore[attr-defined]
            cur = await db.execute(
                "SELECT neuroroute.reserve_provider_neurons(%s, %s, %s) AS admitted",
                (today, self.global_daily_neurons, amount),
            )
            row = await cur.fetchone()
        admitted = bool(row and row.get("admitted"))
        if not admitted:
            return None
        self.neurons_used += amount
        return NeuronReservation(tracker=self, day=today, reserved=amount)

    async def _reconcile_neurons(self, day: date, reserved: int, actual: int) -> None:
        if reserved == actual:
            return
        self._rollover()
        if self.database is None:
            if day == self.day:
                self.neurons_used = max(0, self.neurons_used - reserved + actual)
            return
        async with self.database.transaction() as db:  # type: ignore[attr-defined]
            cur = await db.execute(
                "SELECT neuroroute.reconcile_provider_neurons(%s, %s, %s) AS total",
                (day, reserved, actual),
            )
            row = await cur.fetchone()
        if row is not None and day == self.day:
            self.neurons_used = int(row.get("total") or 0)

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
