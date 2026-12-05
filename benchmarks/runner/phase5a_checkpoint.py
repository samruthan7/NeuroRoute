"""Durable benchmark slot reservations and append-only attempt evidence."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS run (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    manifest_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
    slot TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    idempotency_key TEXT NOT NULL,
    started_at TEXT NOT NULL,
    reason TEXT NOT NULL,
    finished_at TEXT,
    outcome TEXT,
    PRIMARY KEY (slot, attempt)
);
CREATE TABLE IF NOT EXISTS infrastructure_events (
    slot TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    event TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS receipts (
    slot TEXT PRIMARY KEY,
    status_code INTEGER NOT NULL,
    detail TEXT
);
"""


class Journal:
    def __init__(self, path: Path, manifest_sha256: str, *, read_only: bool = False):
        if read_only:
            self.connection = sqlite3.connect(
                path.resolve().as_uri() + "?mode=ro", uri=True
            )
        else:
            self.connection = sqlite3.connect(path, isolation_level="IMMEDIATE")
        try:
            if not read_only:
                self.connection.execute("PRAGMA synchronous = FULL")
                self.connection.executescript(SCHEMA)
                with self.connection:
                    self.connection.execute(
                        "INSERT OR IGNORE INTO run VALUES (1, ?)", (manifest_sha256,)
                    )
            stored = self.connection.execute(
                "SELECT manifest_sha256 FROM run WHERE id = 1"
            ).fetchone()
            if stored != (manifest_sha256,):
                raise ValueError("Checkpoint belongs to another manifest")
        except (sqlite3.Error, ValueError):
            self.connection.close()
            raise

    def close(self) -> None:
        self.connection.close()

    def reserve(self, slot: str, key: str) -> bool:
        """Return true only if this caller acquired the slot for first dispatch."""
        with self.connection:
            result = self.connection.execute(
                """INSERT OR IGNORE INTO attempts
                   (slot, attempt, idempotency_key, started_at, reason)
                   VALUES (?, 1, ?, ?, 'initial')""",
                (slot, key, datetime.now(UTC).isoformat()),
            )
            return result.rowcount == 1

    def finish(self, slot: str, outcome: dict) -> None:
        """Persist a terminal result once, allowing an identical replay."""
        encoded = json.dumps(outcome, sort_keys=True, allow_nan=False)
        with self.connection:
            result = self.connection.execute(
                """UPDATE attempts SET finished_at = ?, outcome = ?
                   WHERE slot = ? AND attempt = 1 AND outcome IS NULL""",
                (datetime.now(UTC).isoformat(), encoded, slot),
            )
            if result.rowcount == 1:
                return
            prior = self.connection.execute(
                "SELECT outcome FROM attempts WHERE slot = ? AND attempt = 1", (slot,)
            ).fetchone()
            if prior != (encoded,):
                raise ValueError(
                    "Outcome cannot replace an existing result or reservation"
                )

    def pending(self) -> dict[str, str]:
        """An unresolved reservation requires reconciliation before resubmission."""
        return dict(
            self.connection.execute(
                """SELECT slot, idempotency_key FROM attempts
                   WHERE outcome IS NULL ORDER BY slot"""
            )
        )

    def record_infrastructure_event(self, slot: str, event: str) -> int:
        with self.connection:
            self.connection.execute(
                "INSERT INTO infrastructure_events VALUES (?, ?, ?)",
                (slot, datetime.now(UTC).isoformat(), event),
            )
            return self.infrastructure_count(slot, event)

    def infrastructure_count(self, slot: str, event: str) -> int:
        return self.connection.execute(
            "SELECT count(*) FROM infrastructure_events WHERE slot = ? AND event = ?",
            (slot, event),
        ).fetchone()[0]

    def outcomes(self) -> dict[str, dict]:
        return {
            slot: json.loads(outcome)
            for slot, outcome in self.connection.execute(
                "SELECT slot, outcome FROM attempts WHERE outcome IS NOT NULL ORDER BY slot"
            )
        }

    def receipt(self, slot: str) -> tuple[int, str | None] | None:
        return self.connection.execute(
            "SELECT status_code, detail FROM receipts WHERE slot = ?", (slot,)
        ).fetchone()

    def record_receipt(self, slot: str, status_code: int, detail: str | None) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT INTO receipts VALUES (?, ?, ?)", (slot, status_code, detail)
            )
