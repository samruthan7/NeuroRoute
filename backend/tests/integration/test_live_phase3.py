"""Phase 3 API integration checks against the migrated local service."""

import json
import os
from uuid import uuid4

import pytest

from ml.collect.pilot import checked, client_for

pytestmark = pytest.mark.skipif(
    os.environ.get("NEUROROUTE_PHASE3_LIVE_TESTS") != "1",
    reason="Requires the Phase 3 migration, loopback backend, Ollama and Supabase",
)


def test_symbolic_graph_sse_replay_and_owner_scope():
    payload = {
        "text": "Add 18 and 24.",
        "calculations": [{"operation": "arithmetic", "expression": "18+24"}],
    }
    with client_for("isolation-a") as owner, client_for("isolation-b") as other:
        preview = checked(owner.post("/api/v1/graphs/compile", json=payload), 200)
        assert preview["family"] == "symbolic"
        assert owner.get(f"/api/v1/graphs/{preview['id']}").status_code == 404
        key = {"Idempotency-Key": uuid4().hex}
        accepted = checked(
            owner.post("/api/v1/graphs/execute", json=payload, headers=key), 202
        )
        path = f"/api/v1/graphs/{accepted['graph_id']}"
        with owner.stream("GET", path + "/events") as response:
            assert response.status_code == 200
            lines = list(response.iter_lines())
        cursors = [
            int(line.split(": ", 1)[1]) for line in lines if line.startswith("id: ")
        ]
        assert cursors == list(range(1, len(cursors) + 1))
        assert "event: graph.completed" in lines
        assert any("Exact result: 42" in line for line in lines)
        replay = owner.get(
            path + "/events", headers={"Last-Event-ID": str(cursors[-2])}
        )
        assert f"id: {cursors[-1]}" in replay.text
        assert f"id: {cursors[-2]}\n" not in replay.text
        duplicate = checked(
            owner.post("/api/v1/graphs/execute", json=payload, headers=key), 202
        )
        assert duplicate["graph_id"] == accepted["graph_id"]
        for suffix in ("", "/nodes", "/telemetry", "/events"):
            assert other.get(path + suffix).status_code == 404


def test_real_evidence_ingestion_retrieval_and_owner_scope():
    with client_for("isolation-a") as owner, client_for("isolation-b") as other:
        document = checked(
            owner.post(
                "/api/v1/evidence",
                json={
                    "source": "phase3-live-fixture.txt",
                    "content": "The research station call sign is ARROW. This passage is a development fixture.",
                },
            ),
            201,
        )
        payload = {
            "text": "What is the research station call sign?",
            "document_id": document["document_id"],
            "budget": {"deadline_seconds": 90, "max_output_tokens": 48},
        }
        assert other.post("/api/v1/graphs/compile", json=payload).status_code == 404
        accepted = checked(
            owner.post(
                "/api/v1/graphs/execute",
                json=payload,
                headers={"Idempotency-Key": uuid4().hex},
            ),
            202,
        )
        path = f"/api/v1/graphs/{accepted['graph_id']}"
        with owner.stream("GET", path + "/events") as response:
            assert response.status_code == 200
            lines = list(response.iter_lines())
        assert "event: graph.completed" in lines
        assert any(
            document["document_id"] in line and "chunk_id" in line for line in lines
        )


def test_live_symbolic_revision_preserves_completed_ancestor():
    payload = {
        "text": "Compute the supplied expression.",
        "calculations": [{"operation": "arithmetic", "expression": "6*7"}],
    }
    with client_for("isolation-a") as owner, client_for("isolation-b") as other:
        accepted = checked(
            owner.post(
                "/api/v1/graphs/execute",
                json=payload,
                headers={"Idempotency-Key": uuid4().hex},
            ),
            202,
        )
        path = f"/api/v1/graphs/{accepted['graph_id']}"
        original = owner.get(path + "/events")
        assert "Exact result: 42" in original.text
        cursor = checked(owner.get(path), 200)["event_cursor"]
        revision = {
            "node_id": "calculate-1",
            "calculation": {"operation": "arithmetic", "expression": "7*7"},
        }
        key = {"Idempotency-Key": uuid4().hex}
        assert (
            other.post(path + "/revisions", json=revision, headers=key).status_code
            == 404
        )
        assert (
            checked(owner.post(path + "/revisions", json=revision, headers=key), 202)[
                "revision"
            ]
            == 1
        )
        response = owner.get(path + "/events", headers={"Last-Event-ID": str(cursor)})
        assert "event: graph.revised" in response.text
        assert '"retained": ["analysis"]' in response.text
        assert "Exact result: 49" in response.text
        assert (
            checked(owner.post(path + "/revisions", json=revision, headers=key), 202)[
                "revision"
            ]
            == 1
        )
        assert checked(owner.get(path), 200)["definition"]["revision"] == 0


def test_live_cancel_is_owner_scoped_and_idempotent():
    payload = {
        "text": "Add two pairs.",
        "calculations": [
            {"operation": "arithmetic", "expression": "12+30"},
            {"operation": "arithmetic", "expression": "12+31"},
        ],
    }
    with client_for("isolation-a") as owner, client_for("isolation-b") as other:
        accepted = checked(
            owner.post(
                "/api/v1/graphs/execute",
                json=payload,
                headers={"Idempotency-Key": uuid4().hex},
            ),
            202,
        )
        path = f"/api/v1/graphs/{accepted['graph_id']}"
        assert other.post(path + "/cancel").status_code == 404
        assert checked(owner.post(path + "/cancel"), 200)["status"] == "cancelled"
        assert checked(owner.post(path + "/cancel"), 200)["status"] == "cancelled"
        stream = owner.get(path + "/events")
        assert stream.text.count("event: graph.cancelled") == 1


def test_live_revision_adds_validated_symbolic_branch():
    payload = {
        "text": "Evaluate 6 times 7.",
        "calculations": [{"operation": "arithmetic", "expression": "6*7"}],
    }
    with client_for("isolation-a") as owner:
        accepted = checked(
            owner.post(
                "/api/v1/graphs/execute",
                json=payload,
                headers={"Idempotency-Key": uuid4().hex},
            ),
            202,
        )
        path = f"/api/v1/graphs/{accepted['graph_id']}"
        assert "Exact result: 42" in owner.get(path + "/events").text
        cursor = checked(owner.get(path), 200)["event_cursor"]
        revision = {
            "node_id": "calculate-1",
            "operation": "add_branch",
            "calculation": {"operation": "arithmetic", "expression": "8*9"},
        }
        key = {"Idempotency-Key": uuid4().hex}
        assert (
            checked(owner.post(path + "/revisions", json=revision, headers=key), 202)[
                "revision"
            ]
            == 1
        )
        response = owner.get(path + "/events", headers={"Last-Event-ID": str(cursor)})
        events = [
            json.loads(line[6:])
            for line in response.text.splitlines()
            if line.startswith("data: ")
        ]
        assert events[0]["payload"]["retained"] == ["analysis", "calculate-1"]
        assert (
            events[0]["payload"]["definition"]["revision_reason"]
            == "MANUAL_SYMBOLIC_BRANCH"
        )
        assert json.loads(events[-1]["payload"]["outputs"]["result"]["answer"]) == [
            "42",
            "72",
        ]
