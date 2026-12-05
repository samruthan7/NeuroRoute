"""Process-local admission limits for authenticated expensive requests."""

import math
from time import monotonic
from uuid import UUID


class WriteLimit:
    def __init__(self) -> None:
        self.window = -1
        self.total = 0
        self.owners: dict[UUID, int] = {}

    def retry_after(self, owner: UUID) -> int | None:
        now = monotonic()
        window = int(now // 60)
        if self.window != window:
            self.window = window
            self.total = 0
            self.owners.clear()
        count = self.owners.get(owner, 0)
        if count >= 12 or self.total >= 24:
            return math.ceil((window + 1) * 60 - now)
        self.owners[owner] = count + 1
        self.total += 1
        return None
