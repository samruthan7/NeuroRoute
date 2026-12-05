"""Run the frozen retrieval panel once without exposing authentication details."""

import json
import sys
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

import httpx

ROOT = Path("artifacts/phase4/retrieval-v1")
ORIGIN = "http://127.0.0.1:8000/api/v1"


def client(owner):
    token = Path(f".runtime/isolation-{owner}.token").read_text().strip()
    return httpx.Client(
        trust_env=False, timeout=150, headers={"Authorization": f"Bearer {token}"}
    )


def checked(response):
    response.raise_for_status()
    return response.json()


def run(owner, other, panel, case, record):
    first = panel["directory_chunk"]
    second = panel["answer_chunk"] if case["second_chunk"] == "answer" else first
    ingested = checked(
        owner.post(
            f"{ORIGIN}/evidence",
            json={
                "source": f"phase4-retrieval-v1-{case['id']}",
                "content": first.ljust(512) + second,
            },
        )
    )
    record["ingest"] = ingested
    body = {
        "text": panel["question"],
        "document_id": ingested["document_id"],
        "verify_answer": True,
        "retrieval_output_tokens": panel["retrieval_output_tokens"],
        "max_attempts": case["max_attempts"],
        "budget": {
            key: panel[key] for key in ("deadline_seconds", "max_output_tokens")
        },
    }
    assert other.post(f"{ORIGIN}/graphs/compile", json=body).status_code == 404
    started = monotonic()
    graph = checked(
        owner.post(
            f"{ORIGIN}/graphs/execute",
            json=body,
            headers={"Idempotency-Key": uuid4().hex},
        )
    )
    record["graph_id"] = graph["graph_id"]
    path = f"{ORIGIN}/graphs/{graph['graph_id']}"
    if case["id"] == "attempt-budget-denial":
        # Collect terminal replay after completion to avoid a long-lived SSE connection.
        while monotonic() - started < panel["deadline_seconds"] + 8:
            try:
                snapshot = checked(owner.get(f"{path}/verification"))
            except httpx.TransportError:
                sleep(1)
                continue
            if snapshot["status"] in {
                "completed",
                "abstained",
                "failed",
                "timed_out",
                "cancelled",
            }:
                break
            sleep(1)
    response = owner.get(f"{path}/events")
    response.raise_for_status()
    record["wall_ms"] = (monotonic() - started) * 1000
    record["events"] = [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    record["verification"] = checked(owner.get(f"{path}/verification"))
    record["other_owner"] = {
        suffix: other.get(path + suffix).status_code
        for suffix in ("", "/nodes", "/verification", "/events")
    }


def main():
    raw = (ROOT / "panel.json").read_bytes()
    panel = json.loads(raw)
    budget_retest = sys.argv[1:] == ["--budget-retest"]
    output = "live-budget-retest.jsonl" if budget_retest else "live.jsonl"
    with (
        (ROOT / output).open("x", encoding="utf-8") as stream,
        client("a") as owner,
        client("b") as other,
    ):
        for case in panel["cases"]:
            if budget_retest and case["id"] != "attempt-budget-denial":
                continue
            record = {"id": case["id"], "panel_sha256": sha256(raw).hexdigest()}
            try:
                run(owner, other, panel, case, record)
            except Exception as exc:  # noqa: BLE001 - do not print authentication details
                record["error_type"] = type(exc).__name__
            stream.write(json.dumps(record) + "\n")
            stream.flush()
            print(
                case["id"],
                record.get("verification", {}).get("status"),
                record.get("error_type"),
                flush=True,
            )


if __name__ == "__main__":
    main()
