"""Prospectively seal and execute only the Phase 5A ablation recovery wave."""

import argparse
import asyncio
import ctypes
import json
import os
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import httpx

from backend.app.config import LocalSettings, Settings
from backend.app.execution.guard import ProcessGuard
from backend.app.persistence.database import Database
from benchmarks.runner.phase5a import (
    API,
    ExecutionTask,
    InfrastructureBlocked,
    Slot,
    execute_slot,
    submission,
)
from benchmarks.runner.phase5a_checkpoint import Journal
from benchmarks.runner.phase5a_freeze import checked_protocol
from benchmarks.runner.phase5a_live import backend, verified_authorization
from benchmarks.runner.phase5a_resources import monitor
from benchmarks.runner.phase5a_seal import SOURCES, canonical, provider_identity
from ml.collect.pilot import client_for

ORIGINAL = Path(".runtime/phase5a-test-v1")
PUBLIC = Path("artifacts/phase5a/results-v1")
MODELS = Path("artifacts/phase2b/models-v1")
MARKER = Path(".runtime/ollama.inflight")
VERSION = "phase5a-ablation-recovery-v1"
GAP_SECONDS = 30
MARKER_GRACE = 15
COUNTS = {"F": 30, "G": 20, "H": 5, "I": 10, "J": 20}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_checksums(directory):
    entries = {}
    manifest = directory / "SHA256SUMS"
    for line in manifest.read_text(encoding="ascii").splitlines():
        if not line.strip():
            continue
        expected, name = line.split(maxsplit=1)
        if (
            name in entries
            or Path(name).name != name
            or digest(directory / name) != expected
        ):
            raise ValueError(f"Checksum mismatch in {directory}")
        entries[name] = expected
    return {"manifest_sha256": digest(manifest), "entries": entries}


def originals():
    return {str(path): verify_checksums(path) for path in (ORIGINAL, PUBLIC, MODELS)}


def seal_recovery(directory):
    integrity = originals()
    original_hash, original = checked_protocol(ORIGINAL)
    manifest = json.loads((ORIGINAL / "ablations.json").read_bytes())
    if manifest["protocol_sha256"] != original_hash:
        raise ValueError("Original ablation manifest does not match the protocol")
    slots = [Slot.model_validate(row) for row in manifest["order"]]
    if len({slot.key for slot in slots}) != 85 or any(
        sum(slot.policy == policy for slot in slots) != size
        for policy, size in COUNTS.items()
    ):
        raise ValueError("Unexpected original ablation assignment")
    settings = Settings()
    models, version = provider_identity(settings)
    effective = settings.model_dump(
        include=set(LocalSettings.model_fields) - {"ollama_base_url"}
    )
    if models != original["model_digests"] or effective != original["settings"]:
        raise ValueError("Recovery must use the original models and decoding settings")
    protocol = {
        **manifest,
        "version": VERSION,
        "sealed_at": datetime.now(UTC).isoformat(),
        "provider_version": version,
        "model_digests": models,
        "settings": effective,
        "original_integrity": integrity,
        "infrastructure": {
            "clock_gap_seconds": GAP_SECONDS,
            "marker_drain_seconds": MARKER_GRACE,
        },
        "source_sha256": {
            name: digest(Path(name))
            for name in (
                *SOURCES,
                "docs/PHASE_5A_ABLATION_RECOVERY_PROTOCOL.md",
                "benchmarks/runner/phase5a_recovery.py",
                "ml/evaluate/phase5a_recovery.py",
                "backend/app/api/benchmarks.py",
            )
        },
    }
    directory.mkdir(parents=True)
    path = directory / "recovery.json"
    path.write_bytes(canonical(protocol))
    (directory / "PROTOCOL_SHA256").write_text(digest(path) + "\n", encoding="ascii")


def checked_recovery(directory):
    path = directory / "recovery.json"
    manifest_hash = digest(path)
    protocol = json.loads(path.read_bytes())
    if (
        protocol["version"] != VERSION
        or manifest_hash != (directory / "PROTOCOL_SHA256").read_text().strip()
        or any(
            digest(Path(name)) != expected
            for name, expected in protocol["source_sha256"].items()
        )
        or originals() != protocol["original_integrity"]
    ):
        raise ValueError("Recovery protocol or original evidence changed")
    return manifest_hash, protocol


class ClockGuard:
    def __init__(self, wall=time.time, monotonic=time.monotonic):
        self.wall = wall
        self.monotonic = monotonic
        self.last = (wall(), monotonic())

    def check(self):
        now = (self.wall(), self.monotonic())
        wall, elapsed = (a - b for a, b in zip(now, self.last, strict=True))
        self.last = now
        if elapsed > GAP_SECONDS or abs(wall - elapsed) > GAP_SECONDS:
            raise InfrastructureBlocked("unexpected_clock_gap")


class GuardedClient:
    def __init__(self, api, clock, provider_guard):
        self.api = api
        self.clock = clock
        self.provider_guard = provider_guard

    def post(self, *args, **kwargs):
        self.clock.check()
        self.provider_guard()
        self.clock.check()
        return self.api.post(*args, **kwargs)

    def get(self, *args, **kwargs):
        self.clock.check()
        result = self.api.get(*args, **kwargs)
        self.clock.check()
        return result


def drain_marker(marker=MARKER, clock=time.monotonic, sleep=time.sleep):
    deadline = clock() + MARKER_GRACE
    while marker.exists():
        if clock() >= deadline:
            raise InfrastructureBlocked("persistent_dispatch_marker")
        sleep(0.25)


@contextmanager
def stay_awake():
    kernel = ctypes.windll.kernel32
    if not kernel.SetThreadExecutionState(0x80000001):
        raise InfrastructureBlocked("system_awake_request_failed")
    try:
        yield
    finally:
        kernel.SetThreadExecutionState(0x80000000)


def serial_recovery(api, journal, requests, manifest_hash, provider_guard, clock):
    guarded_api = GuardedClient(api, clock, provider_guard)
    completed = journal.outcomes()
    for slot, endpoint, body in requests:
        if slot.key in completed:
            continue
        key = sha256(f"{VERSION}/{manifest_hash}/{slot.key}".encode()).hexdigest()
        pending = journal.pending()
        replay = slot.key in pending
        try:
            if replay:
                if pending[slot.key] != key:
                    raise InfrastructureBlocked("checkpoint_key_mismatch")
            else:
                clock.check()
                provider_guard()
                if not journal.reserve(slot.key, key):
                    raise InfrastructureBlocked("checkpoint_reservation_failed")
            outcome = execute_slot(guarded_api, journal, slot, key, endpoint, body)
            uncertain = (
                replay
                or journal.infrastructure_count(slot.key, "uncertain_submission") > 0
            )
            outcome["submission_reconciled"] = uncertain
            if uncertain:
                outcome.pop("observed_wall_ms", None)
            journal.finish(slot.key, outcome)
            print(slot.policy, outcome["status"], flush=True)
            drain_marker()
            clock.check()
            if outcome["status"] in {
                "pre_dispatch_rejection",
                "timed_out",
                "failed",
                "cancelled",
            }:
                raise InfrastructureBlocked(
                    "terminal_outcome_requires_infrastructure_review"
                )
        except InfrastructureBlocked as failure:
            journal.record_infrastructure_event(slot.key, str(failure))
            raise


def execute(directory):
    manifest_hash, protocol = checked_recovery(directory)
    settings = Settings()
    if provider_identity(settings) != (
        protocol["model_digests"],
        protocol["provider_version"],
    ):
        raise InfrastructureBlocked("provider_identity_changed")
    effective = settings.model_dump(
        include=set(LocalSettings.model_fields) - {"ollama_base_url"}
    )
    if effective != protocol["settings"]:
        raise InfrastructureBlocked("provider_settings_changed")
    drain_marker()
    token = Path(".runtime/isolation-a.token").read_text().strip()
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        owner = runner.run(Database(settings).authenticate(token))
    if owner is None:
        raise InfrastructureBlocked("owner_authentication_failed")
    data = (ORIGINAL / "execution.jsonl").read_bytes()
    if sha256(data).hexdigest() != protocol["execution_tasks_sha256"]:
        raise ValueError("Execution projection changed")
    tasks = {
        task.id: task
        for line in data.splitlines()
        if (task := ExecutionTask.model_validate_json(line))
    }
    slots = [Slot.model_validate(row) for row in protocol["order"]]
    requests = [
        (slot, *submission(tasks[slot.task], slot, protocol["documents"]))
        for slot in slots
    ]
    baseline = dict(os.environ, ROUTING_EXPERIMENTAL_OWNERS="[]")
    environment = dict(baseline, ROUTING_EXPERIMENTAL_OWNERS=json.dumps([str(owner)]))
    session = uuid4().hex
    evidence = {}
    with stay_awake(), ProcessGuard(directory / ".runner-lock"):
        try:
            with backend(environment), client_for("isolation-a") as api:
                evidence["during"] = verified_authorization(True)

                def provider_guard():
                    drain_marker()
                    try:
                        response = api.get("/readyz", timeout=8)
                    except httpx.TransportError as exc:
                        raise InfrastructureBlocked(
                            "readiness_transport_failed"
                        ) from exc
                    if (
                        response.status_code != 200
                        or response.json().get("status") != "ready"
                    ):
                        raise InfrastructureBlocked("backend_not_ready")

                provider_guard()
                with closing(
                    Journal(directory / "outcomes.sqlite", manifest_hash)
                ) as journal:
                    if not journal.pending() and not journal.outcomes():
                        for _, _, body in requests:
                            response = api.post(
                                API + "/graphs/compile", json=body, timeout=20
                            )
                            if response.status_code != 200:
                                raise InfrastructureBlocked(
                                    "ablation_graph_preflight_failed"
                                )
                        evidence["compiled"] = len(requests)
                    with monitor(directory / f"resources-{session}.jsonl"):
                        serial_recovery(
                            api,
                            journal,
                            requests,
                            manifest_hash,
                            provider_guard,
                            ClockGuard(),
                        )
        finally:
            with backend(baseline):
                evidence["after"] = verified_authorization(False)
            (directory / f"session-{session}.json").write_bytes(canonical(evidence))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--seal", action="store_true")
    args = parser.parse_args()
    (seal_recovery if args.seal else execute)(args.directory)


if __name__ == "__main__":
    main()
