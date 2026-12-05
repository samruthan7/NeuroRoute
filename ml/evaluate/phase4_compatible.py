"""Freeze, preflight and execute the compatible Phase 4 development comparison."""

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

from backend.app.api.graphs import larger_model_revision, retrieval_revision
from backend.app.config import Settings
from backend.app.execution.dag import Graph
from ml.evaluate import phase4_paired as frozen
from ml.evaluate.phase4_learned_arm import (
    KEY,
    OWNER,
    backend,
    check,
    client,
    digest,
    originals,
    probe_authorization,
)

ROOT = frozen.ROOT.with_name("paired-comparison-v3")
PREVIOUS = frozen.ROOT.with_name("paired-comparison-v2")
GRAPH_BUDGET = {"deadline_seconds": 120, "max_output_tokens": 304}
FIXED_BUDGET = {"deadline_seconds": 120, "max_output_tokens": 256}


def save(name, value):
    (ROOT / name).write_bytes(
        (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    )


def sealed_sources():
    return {
        "v1": originals(),
        "v2": {
            name: digest(PREVIOUS / name)
            for expected, name in (
                line.split()
                for line in (PREVIOUS / "SHA256SUMS").read_text().splitlines()
            )
            if check(digest(PREVIOUS / name) == expected)
        },
        "checksum_manifests": {
            str(path): digest(path)
            for path in (frozen.ROOT / "SHA256SUMS", PREVIOUS / "SHA256SUMS")
        },
    }


def budget(policy):
    return FIXED_BUDGET if policy in ("A", "B") else GRAPH_BUDGET


def build_requests(manifest, documents):
    # Exercise the sealed runner's request builder without sending network traffic.
    def deny(request):
        check(
            request.method == "POST"
            and request.url.path in ("/api/v1/runs", "/api/v1/graphs/execute")
        )
        return httpx.Response(422, json={})

    tasks = {task["id"]: task for task in manifest["tasks"]}
    requests = []
    with httpx.Client(transport=httpx.MockTransport(deny)) as api:
        for slot in manifest["order"]:
            row = dict(slot)
            frozen.BUDGET = budget(row["policy"])
            frozen.run_one(
                api, tasks[row["task"]], row["policy"], documents, "offline", row
            )
            requests.append({**slot, "request": row["request"]})
    return requests


def preflight(api, requests):
    observations = []
    for row in requests:
        policy, request = row["policy"], row["request"]
        if policy in ("A", "B"):
            continue
        response = api.post(frozen.PORT + "/graphs/compile", json=request)
        result = {"task": row["task"], "policy": policy, "http": response.status_code}
        if response.status_code != 200:
            observations.append(result)
            continue
        graph = Graph.model_validate(response.json())
        result["family"] = graph.family
        result["initial_generation"] = [
            {"component": node.component, "tokens": node.output_tokens}
            for node in graph.nodes
            if node.output_tokens
        ]
        for node in result["initial_generation"]:
            check(node["tokens"] == 256)
        if graph.retrieval_output_tokens:
            revised = retrieval_revision(graph)
            check(
                next(n.output_tokens for n in revised.nodes if n.id == "generate") == 32
            )
            result["eligible_revision"] = revised.revision_reason
        if graph.escalation_output_tokens:
            revised = larger_model_revision(graph)
            check(
                next(n.output_tokens for n in revised.nodes if n.id == "generate") == 48
            )
            result["eligible_revision"] = revised.revision_reason
        observations.append(result)
    save("preflight.json", observations)
    check(len(observations) == 36 and all(row["http"] == 200 for row in observations))
    check(
        sum(
            row["policy"] == "E" and bool(row["initial_generation"])
            for row in observations
        )
        == 10
    )
    check(
        sum(
            row.get("eligible_revision") == "RETRIEVAL_ESCALATION"
            for row in observations
        )
        == 6
    )
    check(
        sum(row.get("eligible_revision") == "LARGER_MODEL" for row in observations) == 2
    )


def execute():
    source = sealed_sources()
    path = frozen.ROOT / "manifest.json"
    manifest = json.loads(path.read_bytes())
    check(digest(Path(frozen.__file__)) == manifest["runner_sha256"])
    check(digest(frozen.DEV) == manifest["development_sha256"])
    config = Settings()
    check(not config.routing_experimental_owners)
    check(config.model_dump(include=set(manifest["settings"])) == manifest["settings"])
    doc_bytes = (frozen.ROOT / "document-ingest.json").read_bytes()
    documents = json.loads(doc_bytes)
    tasks = {task["id"]: task for task in manifest["tasks"]}
    check(
        set(documents)
        == {
            key
            for key, task in tasks.items()
            if task["category"] == "evidence_grounded"
        }
    )
    requests = build_requests(manifest, documents)
    ROOT.mkdir(parents=True, exist_ok=False)
    (ROOT / "document-ingest.json").write_bytes(doc_bytes)
    manifest.update(
        version="phase4-paired-development-v3",
        budget=GRAPH_BUDGET,
        fixed_budget=FIXED_BUDGET,
        per_generation_cap=256,
        retrieval_reserve=32,
        larger_model_reserve=48,
        max_graph_attempts=12,
        max_verification_attempts=2,
        max_graph_revisions=1,
        source_manifest_sha256=digest(path),
        execution_runner_sha256=digest(Path(__file__)),
        source_checksums=source,
        frozen_utc=datetime.now(UTC).isoformat(),
    )
    save("manifest.json", manifest)
    save("requests.json", requests)
    key_prefix = digest(ROOT / "manifest.json")[:12]
    environment = os.environ.copy()
    audit = {}
    try:
        with backend(environment):
            audit["before"] = probe_authorization(False)
        with (
            backend({**environment, KEY: json.dumps([OWNER])}),
            client("isolation-a") as api,
        ):
            audit["during"] = probe_authorization(True)
            model = api.get(frozen.PORT + "/models/status")
            check(model.status_code == 200 and model.json()["learned_available"])
            audit["predictor"] = model.json()
            preflight(api, requests)
            print("Read-only preflight passed for all 36 graphs", flush=True)
            with (ROOT / "live.jsonl").open("x", encoding="utf-8") as stream:
                for request in requests:
                    item = {key: request[key] for key in ("task", "policy")}
                    row = {**item, "started_at_utc": datetime.now(UTC).isoformat()}
                    frozen.BUDGET = budget(item["policy"])
                    try:
                        frozen.run_one(
                            api,
                            tasks[item["task"]],
                            item["policy"],
                            documents,
                            f"phase4-v3-{key_prefix}-{item['task']}-{item['policy']}",
                            row,
                        )
                    except Exception as exc:  # noqa: BLE001 - store only a safe exception type
                        row.update(status="failed", error_type=type(exc).__name__)
                    row["finished_at_utc"] = datetime.now(UTC).isoformat()
                    check(row.get("request") == request["request"])
                    stream.write(json.dumps(row) + "\n")
                    stream.flush()
                    print(item["task"], item["policy"], row["status"], flush=True)
    finally:
        with backend(environment):
            audit["after"] = probe_authorization(False)
        save("authorization.json", audit)
        check(audit.get("before") == audit["after"] and sealed_sources() == source)
        print("Original authorization and source checksums verified", flush=True)


if __name__ == "__main__":
    try:
        execute()
    except Exception as exc:  # noqa: BLE001 - keep exception details out of console output
        print("Compatible evaluation:", type(exc).__name__, file=sys.stderr)
        raise SystemExit(1) from None
