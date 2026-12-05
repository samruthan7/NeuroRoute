"""Exercise the owner-scoped Studio discovery endpoints."""

import os
from uuid import uuid4

import httpx
import pytest

from ml.collect.pilot import client_for

pytestmark = pytest.mark.skipif(
    os.environ.get("NEUROROUTE_LIVE_TESTS") != "1",
    reason="Requires the live loopback API and its authenticated owners",
)


def test_studio_reads_require_authentication_and_bound_page_sizes():
    with (
        client_for("isolation-a") as first,
        client_for("isolation-b") as second,
        httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False) as anonymous,
    ):
        for route in (
            "session",
            "graphs",
            "evidence",
            "system/resources",
            "system/nli",
            f"graphs/{uuid4()}/retrieval",
        ):
            assert anonymous.get(f"/api/v1/{route}").status_code == 401
        scopes = [client.get("/api/v1/session") for client in (first, second)]
        assert all(response.status_code == 200 for response in scopes)
        assert scopes[0].json()["workspace_id"] != scopes[1].json()["workspace_id"]
        for route in ("graphs", "evidence"):
            page = first.get(f"/api/v1/{route}?limit=1")
            assert page.status_code == 200
            assert len(page.json()) <= 1
            assert first.get(f"/api/v1/{route}?limit=51").status_code == 422


def test_studio_system_observations_and_filtered_history():
    with client_for("isolation-a") as first, client_for("isolation-b") as second:
        for client in (first, second):
            host = client.get("/api/v1/system/resources")
            assert host.status_code == 200 and host.json()["scope"] == "host"
            nli = client.get("/api/v1/system/nli")
            assert nli.status_code == 200 and nli.json()["registered"]
            assert nli.json()["numerical_reliability"] is None
            assert nli.json()["semantic_acceptance"] is False

        task = f"Studio history {uuid4()} 100%_literal"
        submitted = first.post(
            "/api/v1/graphs/execute",
            headers={"Idempotency-Key": uuid4().hex},
            json={
                "text": task,
                "calculations": [{"operation": "arithmetic", "expression": "1+1"}],
            },
        )
        assert submitted.status_code == 202
        graph_id = submitted.json()["graph_id"]
        filters = {"task": task.upper(), "created_from": "2026-01-01T00:00:00Z"}
        assert [
            row["id"] for row in first.get("/api/v1/graphs", params=filters).json()
        ] == [graph_id]
        assert second.get("/api/v1/graphs", params=filters).json() == []
        assert first.get("/api/v1/graphs", params={**filters, "offset": 1}).json() == []
        assert (
            first.get("/api/v1/graphs", params={**filters, "policy": "learned"}).json()
            == []
        )
        assert (
            first.get(
                "/api/v1/graphs",
                params={**filters, "created_before": "2026-01-02T00:00:00Z"},
            ).json()
            == []
        )
        for invalid in (
            {"policy": "unknown"},
            {"task": " "},
            {"created_from": "2026-01-01T00:00:00"},
            {**filters, "created_before": filters["created_from"]},
        ):
            assert first.get("/api/v1/graphs", params=invalid).status_code == 422
        assert first.get(f"/api/v1/graphs/{graph_id}/retrieval").json()["batches"] == []
        assert second.get(f"/api/v1/graphs/{graph_id}/retrieval").status_code == 404
