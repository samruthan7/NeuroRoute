"""Interrupt a live symbolic graph and replay its journal across a backend restart."""

import json
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

import httpx

from benchmarks.runner.phase3_live import events
from ml.collect.pilot import checked, client_for


def launch(owner):
    process = subprocess.Popen(
        [sys.executable, "-m", "backend.app.main"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = monotonic() + 15
    while process.poll() is None and monotonic() < deadline:
        try:
            if owner.get("/healthz", timeout=0.5).status_code == 200:
                return process
        except httpx.TransportError:
            pass
        sleep(0.1)
    stop(process)
    raise RuntimeError("verification backend did not start")


def stop(process):
    if process.poll() is None:
        process.kill()
        process.wait(timeout=5)


def verify():
    with client_for("isolation-a") as owner:
        try:
            owner.get("/healthz", timeout=0.5)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            pass
        else:
            raise RuntimeError("stop the existing verification backend first")
        process = launch(owner)
        try:
            response = checked(
                owner.post(
                    "/api/v1/graphs/execute",
                    json={
                        "text": "Compute 6 times 7 and 8 times 9.",
                        "calculations": [
                            {"operation": "arithmetic", "expression": "6*7"},
                            {"operation": "arithmetic", "expression": "8*9"},
                        ],
                    },
                    headers={"Idempotency-Key": uuid4().hex},
                ),
                202,
            )
            path = f"/api/v1/graphs/{response['graph_id']}"
            committed = []
            with owner.stream("GET", path + "/events") as stream:
                assert stream.status_code == 200
                for line in stream.iter_lines():
                    if line.startswith("data: "):
                        event = json.loads(line[6:])
                        committed.append(event)
                        if (
                            event["kind"] == "node.completed"
                            and event["node_id"] == "analysis"
                        ):
                            stop(process)
                            break
            assert committed[-1]["node_id"] == "analysis"
        finally:
            stop(process)
        process = launch(owner)
        try:
            replay = events(owner.get(path + "/events", timeout=35))
            assert replay[: len(committed)] == committed
            assert [item["sequence"] for item in replay] == list(
                range(1, len(replay) + 1)
            )
            assert (
                sum(
                    item["kind"] == "node.started" and item["node_id"] == "analysis"
                    for item in replay
                )
                == 1
            )
            assert any(item["kind"] == "graph.recovered" for item in replay)
            assert replay[-1]["kind"] in {"graph.completed", "graph.failed"}
            resumed = events(
                owner.get(
                    path + "/events",
                    headers={"Last-Event-ID": str(committed[-1]["sequence"])},
                )
            )
            assert resumed == replay[len(committed) :]
            return {"committed_before_restart": committed, "persisted_replay": replay}
        finally:
            stop(process)


if __name__ == "__main__":
    result = verify()
    with Path("artifacts/phase3/v1/restart-replay.json").open(
        "x", encoding="utf-8"
    ) as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
