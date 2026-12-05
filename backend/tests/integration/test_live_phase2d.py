import os
from time import monotonic, sleep
from uuid import uuid4

import pytest

from ml.collect.pilot import checked, client_for

pytestmark = pytest.mark.skipif(
    os.environ.get("NEUROROUTE_LIVE_TESTS") != "1",
    reason="Requires the Phase 2D loopback backend, Ollama and Supabase",
)


def test_live_routing_contract_and_two_owner_isolation() -> None:
    payload = {
        "text": "What is 4 multiplied by 6?",
        "mode": "shadow",
        "symbolic": {"operation": "arithmetic", "expression": "4*6"},
    }
    with client_for("isolation-a") as owner, client_for("isolation-b") as other:
        assert checked(owner.get("/api/v1/models/status"), 200)["learned_available"]
        assert any(
            row["default"] for row in owner.get("/api/v1/routing/policies").json()
        )
        denied = other.post(
            "/api/v1/routing/preview", json={**payload, "mode": "learned"}
        )
        assert denied.status_code == 403
        preview = checked(owner.post("/api/v1/routing/preview", json=payload), 200)
        assert preview["decision"]["selected"] == "symbolic"
        assert preview["shadow"] is not None
        headers = {"Idempotency-Key": uuid4().hex}
        accepted = checked(
            owner.post("/api/v1/runs", json=payload, headers=headers), 202
        )
        path = f"/api/v1/runs/{accepted['run_id']}"
        deadline = monotonic() + 15
        while monotonic() < deadline:
            run = checked(owner.get(path), 200)
            if run["status"] == "completed":
                break
            sleep(0.25)
        assert run["result"] == {"result": "24"}
        history = checked(owner.get(path + "/routing"), 200)
        assert history["decisions"][0]["shadow"] is not None
        assert len(checked(owner.get(path + "/telemetry"), 200)["attempts"]) == 1
        duplicate = checked(
            owner.post("/api/v1/runs", json=payload, headers=headers), 202
        )
        assert duplicate["run_id"] == accepted["run_id"]
        for suffix in ("", "/routing", "/telemetry"):
            assert other.get(path + suffix).status_code == 404
