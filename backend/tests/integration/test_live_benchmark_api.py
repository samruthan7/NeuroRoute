"""Exercise aggregate publication through the authenticated loopback service."""

import asyncio
import json
import os
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from backend.app.api.benchmarks import PUBLICATIONS
from backend.app.config import Settings
from backend.app.persistence.database import Database
from ml.collect.pilot import client_for

pytestmark = pytest.mark.skipif(
    os.environ.get("NEUROROUTE_LIVE_TESTS") != "1",
    reason="Requires the live loopback API and its two authenticated owners",
)


def test_benchmark_publication_is_owner_scoped():
    token = Path(".runtime/isolation-a.token").read_text(encoding="utf-8").strip()
    loop = asyncio.SelectorEventLoop if os.name == "nt" else None
    with asyncio.Runner(loop_factory=loop) as runner:
        owner = runner.run(Database(Settings()).authenticate(token))
    assert owner is not None
    benchmark_id = str(uuid4())
    target = PUBLICATIONS / str(owner) / f"{benchmark_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    publication = {
        "id": benchmark_id,
        "provenance": {
            "dataset": "synthetic-test",
            "rubric": "synthetic-test",
            "protocol_sha256": "1" * 64,
            "result_sha256": "2" * 64,
            "configuration_sha256": "3" * 64,
        },
        "policies": {},
        "comparisons": [],
        "pareto_policies": [],
        "limitations": [],
    }
    path = f"/api/v1/benchmarks/{benchmark_id}"
    with target.open("x", encoding="utf-8") as stream:
        json.dump(publication, stream)
    try:
        with (
            client_for("isolation-a") as primary,
            client_for("isolation-b") as other,
            httpx.Client(
                base_url="http://127.0.0.1:8000", trust_env=False
            ) as anonymous,
        ):
            response = primary.get(path)
            assert response.status_code == 200
            assert response.json() == publication
            assert other.get(path).status_code == 404
            assert anonymous.get(path).status_code == 401
            target.write_text(
                json.dumps(dict(publication, answer="sentinel-answer")),
                encoding="utf-8",
            )
            failure = primary.get(path)
            assert failure.status_code == 503
            assert "sentinel-answer" not in failure.text
    finally:
        target.unlink()
