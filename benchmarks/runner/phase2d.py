"""Run a bounded Phase 2D development replay through the authenticated local API."""

import argparse
import json
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from backend.app.schemas import RunSnapshotV1
from ml.collect.phase2a import score
from ml.collect.pilot import client_for
from ml.prepare.phase2a import load_development

MODES = ("fixed-fast", "fixed-strong", "capability", "learned")
CATEGORIES = (
    "arithmetic",
    "algebra",
    "logic",
    "structured",
    "evidence_grounded",
)


def replay(output: Path) -> None:
    manifest, tasks = load_development(full=True)
    pool = sorted(tasks, key=lambda task: (task.id[-2:], task.id))
    selected = []
    groups = set()
    for category in CATEGORIES:
        new = []
        for task in pool:
            if task.category == category and task.group not in groups:
                new.append(task)
                groups.add(task.group)
                if len(new) == 2:
                    break
        selected.extend(new)
    restrictive = [task for task in pool if task.group not in groups]
    for task in restrictive:
        if task.group not in groups:
            selected.append(task)
            groups.add(task.group)
            if len(selected) == 12:
                break
    assert len(selected) == 12 and all(
        task.split in {"train", "validation"} for task in selected
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with (
        output.open("x", encoding="utf-8") as stream,
        client_for("isolation-a") as client,
    ):

        def record(row):
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()

        record(
            {
                "version": "phase2d-development-v1",
                "manifest_sha256": manifest,
                "selection": "Up to two distinct groups per supported category, sorted by ordinal then ID, then unused groups to reach 12. Last two tasks use a two-token cap.",
                "tasks": [task.id for task in selected],
                "model_status": client.get("/api/v1/models/status").json(),
            }
        )
        order = [(task, mode, "blocked") for mode in MODES for task in selected[:6]]
        order += [
            (task, mode, "mixed")
            for i, task in enumerate(selected[6:])
            for mode in MODES[i % 4 :] + MODES[: i % 4]
        ]
        order += [
            (task, "shadow", "shadow")
            for task in (selected[0], selected[4], selected[8])
        ]
        for index, (task, mode, block) in enumerate(order, 1):
            body = {"text": task.prompt, "mode": mode}
            if task.symbolic is not None:
                body["symbolic"] = task.symbolic.model_dump()
            if task in selected[-2:]:
                body["max_output_tokens"] = 2
            start = monotonic()
            accepted = client.post(
                "/api/v1/runs", json=body, headers={"Idempotency-Key": uuid4().hex}
            )
            row = {
                "index": index,
                "task_id": task.id,
                "category": task.category,
                "mode": mode,
                "block": block,
                "post_status": accepted.status_code,
                "request": body,
                "accepted": accepted.json(),
            }
            if accepted.status_code != 202:
                row["client_wall_ms"] = (monotonic() - start) * 1000
                row["correct"] = False
                record(row)
                continue
            path = f"/api/v1/runs/{accepted.json()['run_id']}"
            while monotonic() - start < 100:
                response = client.get(path)
                response.raise_for_status()
                snapshot = RunSnapshotV1.model_validate(response.json())
                if snapshot.status in {"completed", "failed", "cancelled"}:
                    row["client_wall_ms"] = (monotonic() - start) * 1000
                    row["run"] = response.json()
                    row["correct"] = (
                        score(task, snapshot)
                        if snapshot.status == "completed"
                        else False
                    )
                    row["routing"] = client.get(path + "/routing").json()
                    row["telemetry"] = client.get(path + "/telemetry").json()
                    record(row)
                    break
                sleep(0.3)
            else:
                raise RuntimeError("development run did not finish")

        for mode in ("capability", "fixed-fast"):
            payload = {
                "text": "Return the integer 2.",
                "mode": mode,
                "max_latency_ms": 100,
            }
            response = client.post("/api/v1/routing/preview", json=payload)
            record(
                {
                    "probe": "deadline_preview",
                    "status": response.status_code,
                    "body": response.json(),
                }
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    replay(parser.parse_args().output)
