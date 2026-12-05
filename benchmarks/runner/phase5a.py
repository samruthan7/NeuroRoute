"""Execute label-free, manifest-bound benchmark submissions through the real API."""

import json
import time
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict

from backend.app.execution.guard import ProcessGuard
from backend.app.schemas import SymbolicInput
from benchmarks.runner.phase5a_checkpoint import Journal
from benchmarks.runner.phase5a_freeze import (
    ablation_order,
    check_test_manifest,
    checked_protocol,
)

API = "http://127.0.0.1:8000/api/v1"
POLICIES = ("A", "B", "C", "D", "E")
TERMINAL = {"completed", "failed", "abstained", "timed_out", "cancelled"}
RETRYABLE_HTTP = {500, 502, 503, 504}


class ExecutionTask(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    category: str
    prompt: str
    symbolic: SymbolicInput | None = None
    question: str | None = None
    required_json_fields: tuple[str, ...] = ()
    arithmetic_candidate: bool = False


class Slot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    task: str
    policy: Literal["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"]

    @property
    def key(self) -> str:
        return f"{self.policy}/{self.task}"


def submission(
    task: ExecutionTask, slot: Slot, documents: dict[str, str]
) -> tuple[str, dict]:
    fixed = slot.policy in {"A", "B"}
    budget = {"deadline_seconds": 120, "max_output_tokens": 256 if fixed else 304}
    if fixed:
        return "/runs", {
            "component": "qwen-fast" if slot.policy == "A" else "qwen-strong",
            "input": {"text": task.prompt},
            "budget": budget,
        }
    verified = slot.policy in {"D", "E", "F", "G", "J"}
    body = {
        "text": task.prompt,
        "budget": budget,
        "verify_answer": verified,
        "routing_mode": {
            "E": "learned",
            "F": "fixed-strong",
            "J": "learned",
        }.get(slot.policy, "capability"),
        "automatic_escalation": slot.policy not in {"F", "G"},
        "use_residency": slot.policy != "J",
    }
    if task.symbolic and slot.policy not in {"F", "I"}:
        body["calculations"] = [task.symbolic.model_dump(mode="json")]
        body["generate_arithmetic_candidate"] = verified and task.arithmetic_candidate
    if task.category == "evidence_grounded" and slot.policy != "H":
        body["document_id"] = documents[task.id]
        body["text"] = task.question or task.prompt.split("\nQuestion:", 1)[1].strip()
        body["retrieval_output_tokens"] = 32 if verified else 0
    if verified and task.required_json_fields:
        body["required_json_fields"] = list(task.required_json_fields)
        if slot.policy != "F":
            body["escalation_output_tokens"] = 48
    return "/graphs/execute", body


class InfrastructureBlocked(RuntimeError):
    """The original submission could not be safely reconciled."""


def submit(api, journal, slot, key, endpoint, body):
    while journal.infrastructure_count(slot, "submission_request") < 3:
        journal.record_infrastructure_event(slot, "submission_request")
        try:
            response = api.post(
                API + endpoint, json=body, headers={"Idempotency-Key": key}, timeout=125
            )
        except httpx.TransportError:
            response = None
        if response is not None and response.status_code not in RETRYABLE_HTTP:
            return response
        journal.record_infrastructure_event(slot, "uncertain_submission")
        time.sleep(1)
    raise InfrastructureBlocked(f"Submission remained uncertain for {slot}")


def fetch(api, journal, slot, path):
    for attempt in range(3):
        try:
            response = api.get(API + path, timeout=5)
            if response.status_code not in RETRYABLE_HTTP:
                response.raise_for_status()
                return response
        except httpx.TransportError:
            pass
        journal.record_infrastructure_event(slot, "read_failed")
        if attempt < 2:
            time.sleep(0.5)
    raise InfrastructureBlocked(f"Outcome read did not settle for {slot}")


def execute_slot(api, journal, slot, key, endpoint, body):
    started_at = datetime.now(UTC).isoformat()
    started = time.monotonic()
    fixed = endpoint == "/runs"
    receipt = journal.receipt(slot.key)
    if receipt is None:
        response = submit(api, journal, slot.key, key, endpoint, body)
        status_code = response.status_code
        if status_code not in {202, 400, 422}:
            raise InfrastructureBlocked(f"Unexpected submission status for {slot.key}")
        field = ("run_id" if fixed else "graph_id") if status_code == 202 else "error"
        detail = response.json().get(field)
        if not isinstance(detail, str):
            raise InfrastructureBlocked(f"Missing submission receipt for {slot.key}")
        journal.record_receipt(slot.key, status_code, detail)
    else:
        status_code, detail = receipt
    result = {"started_at": started_at, "submission_status": status_code}
    if status_code != 202:
        result.update(
            status="pre_dispatch_rejection",
            error=detail,
            observed_wall_ms=(time.monotonic() - started) * 1000,
        )
    else:
        run_id = detail
        path = f"/{'runs' if fixed else 'graphs'}/{run_id}"
        deadline = started + 140
        while True:
            snapshot = fetch(api, journal, slot.key, path).json()
            if snapshot["status"] in TERMINAL:
                break
            if time.monotonic() >= deadline:
                raise InfrastructureBlocked(
                    f"Terminal state unavailable for {slot.key}"
                )
            time.sleep(0.5)
        observed_wall_ms = (time.monotonic() - started) * 1000
        result.update(run_id=run_id, status=snapshot["status"], snapshot=snapshot)
        response = fetch(
            api, journal, slot.key, path + ("/telemetry" if fixed else "/events")
        )
        if fixed:
            result["telemetry"] = response.json()
            result["answer"] = (snapshot.get("result") or {}).get("answer")
        else:
            events = [
                json.loads(line[6:])
                for line in response.text.splitlines()
                if line.startswith("data: ")
            ]
            result["events"] = events
            outputs = events[-1]["payload"].get("outputs") if events else None
            result["answer"] = (outputs or {}).get("result", {}).get("answer")
        result["observed_wall_ms"] = observed_wall_ms
    result["finished_at"] = datetime.now(UTC).isoformat()
    return result


def run(api: httpx.Client, manifest_path: Path, tasks_path: Path, checkpoint: Path):
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)
    wave = manifest.get("wave", "primary")
    if manifest.get("population") == "test" and wave == "primary":
        check_test_manifest(manifest_path, manifest)
    elif manifest.get("population") not in {"development", "test"}:
        raise ValueError("Unknown run population")
    source = tasks_path.read_bytes()
    if sha256(source).hexdigest() != manifest["execution_tasks_sha256"]:
        raise ValueError("Execution inputs differ from the manifest")
    tasks = [ExecutionTask.model_validate_json(line) for line in source.splitlines()]
    if manifest.get("population") == "test" and wave != "primary":
        protocol_sha, protocol = checked_protocol(manifest_path.parent)
        if (
            wave != "ablations"
            or manifest.get("protocol_sha256") != protocol_sha
            or manifest["order"] != ablation_order(tasks, protocol["order"])
        ):
            raise ValueError("Ablation order differs from the sealed eligibility rules")
    by_id = {task.id: task for task in tasks}
    slots = [Slot.model_validate(row) for row in manifest["order"]]
    if len(by_id) != len(tasks) or len({slot.key for slot in slots}) != len(slots):
        raise ValueError("Duplicate execution identity")
    if any(slot.task not in by_id for slot in slots):
        raise ValueError("Order references missing execution input")
    digest = sha256(raw).hexdigest()
    requests = [
        submission(by_id[slot.task], slot, manifest["documents"]) for slot in slots
    ]
    lock = checkpoint.with_name(checkpoint.name + ".lock")
    with ProcessGuard(lock), closing(Journal(checkpoint, digest)) as journal:
        completed = journal.outcomes()
        pending = journal.pending()
        for slot, (endpoint, body) in zip(slots, requests, strict=True):
            if slot.key in completed:
                continue
            key = sha256(f"phase5a/{digest}/{slot.key}".encode()).hexdigest()
            replay = slot.key in pending
            if replay:
                if pending[slot.key] != key:
                    raise InfrastructureBlocked("Stored idempotency key does not match")
            elif not journal.reserve(slot.key, key):
                raise InfrastructureBlocked("Another runner reserved the slot")
            outcome = execute_slot(api, journal, slot, key, endpoint, body)
            outcome["reconciled_after_interrupt"] = replay
            reconciled = (
                replay
                or journal.infrastructure_count(slot.key, "uncertain_submission") > 0
            )
            outcome["submission_reconciled"] = reconciled
            if reconciled:
                outcome.pop("observed_wall_ms", None)
            journal.finish(slot.key, outcome)
            print(slot.key, outcome["status"], flush=True)
