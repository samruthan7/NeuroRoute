import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from backend.app.api import host_resources
from backend.app.execution import nli
from backend.app.main import create_app


async def test_host_cache_coalesces_and_reuses_samples(monkeypatch):
    calls = []

    def sample():
        calls.append(1)
        return host_resources.HostResources(sampled_at=datetime.now(UTC), cpu_percent=0)

    monkeypatch.setattr(host_resources, "sample_host", sample)
    cache = host_resources.HostResourceCache()
    first, second = await asyncio.gather(cache.read(), cache.read())
    assert first is second is await cache.read()
    assert first.gpu_utilization_percent is None
    assert len(calls) == 1
    cache.expires = 0
    assert await cache.read() is not first
    assert len(calls) == 2


@pytest.mark.parametrize(
    ("returncode", "expected"),
    [(0, "initialized"), (10, "initialization_failure"), (1, "execution_failure")],
)
async def test_nli_readiness_tracks_worker_outcomes(
    monkeypatch, tmp_path, returncode, expected
):
    monkeypatch.setattr(nli, "MODEL_DIR", tmp_path)
    monkeypatch.setattr(nli, "_last_observation", None)
    monkeypatch.setattr(nli, "find_spec", lambda _: object())
    assert nli.readiness().status == "unavailable"
    for name in nli.CHECKSUMS:
        (tmp_path / name).touch()
    assert nli.readiness().status == "available"

    async def run_worker(*_):
        return returncode, b'{"predictions":[{"label":"neutral","score":0.5}]}'

    monkeypatch.setattr(nli, "run_worker", run_worker)
    batch = nli.Batch(pairs=(nli.Pair(premise="p", claim="q"),))
    deadline = asyncio.get_running_loop().time() + 3
    if returncode:
        with pytest.raises(ValueError, match="nli_worker_failed"):
            await nli.check_in_worker(batch, deadline)
    else:
        await nli.check_in_worker(batch, deadline)
    status = nli.readiness()
    assert status.status == expected
    assert status.observed_at is not None
    assert status.registered and status.numerical_reliability is None
    assert not status.semantic_acceptance


async def test_studio_system_routes_authenticate_and_return_no_owner_data():
    app = create_app()

    async def authenticate(token):
        return {"a" * 43: first, "b" * 43: second}.get(token)

    first, second = uuid4(), uuid4()
    app.state.database = SimpleNamespace(authenticate=authenticate)
    app.state.host_resources = host_resources.HostResourceCache()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://studio"
    ) as client:
        for path in ("system/resources", "system/nli"):
            assert (await client.get(f"/api/v1/{path}")).status_code == 401
            results = [
                await client.get(
                    f"/api/v1/{path}", headers={"Authorization": f"Bearer {key * 43}"}
                )
                for key in "ab"
            ]
            assert [result.status_code for result in results] == [200, 200]
            assert results[0].json() == results[1].json()
            assert all(str(owner) not in results[0].text for owner in (first, second))


async def test_retrieval_returns_nullable_scores_only_for_graph_owner():
    app = create_app()
    owner, other, graph, doc, first, second = (uuid4() for _ in range(6))

    async def authenticate(token):
        return {"a" * 43: owner, "b" * 43: other}.get(token)

    async def find(principal, *, graph_id):
        if (principal, graph_id) == (owner, graph):
            return {"id": graph}
        return None

    async def fetchall():
        return [
            {
                "sequence": 4,
                "node_id": "retrieve",
                "chunks": [
                    {
                        "document_id": doc,
                        "chunk_id": first,
                        "source": "Example",
                        "similarity": 0.0,
                        "content": "ignored",
                    },
                    {"document_id": doc, "chunk_id": second, "source": "Older example"},
                ],
            }
        ]

    async def execute(query, params):
        assert "owner_id=%s AND graph_id=%s" in query
        assert params == (owner, graph)
        return SimpleNamespace(fetchall=fetchall)

    @asynccontextmanager
    async def transaction(principal):
        assert principal == owner
        yield SimpleNamespace(execute=execute)

    app.state.database = SimpleNamespace(
        authenticate=authenticate, transaction=transaction
    )
    app.state.graph_store = SimpleNamespace(find=find)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://studio"
    ) as client:
        path = f"/api/v1/graphs/{graph}/retrieval"
        assert (await client.get(path)).status_code == 401
        assert (
            await client.get(path, headers={"Authorization": "Bearer " + "b" * 43})
        ).status_code == 404
        response = await client.get(
            path, headers={"Authorization": "Bearer " + "a" * 43}
        )
        assert response.status_code == 200
        result = response.json()
        assert result["metric"] == "cosine_similarity"
        chunks = result["batches"][0]["chunks"]
        assert [chunk["similarity"] for chunk in chunks] == [0.0, None]
        assert all("content" not in chunk for chunk in chunks)


async def test_history_filter_validation_and_owner_query_parameters():
    app = create_app()
    owner = uuid4()
    calls = []

    async def authenticate(_):
        return owner

    async def fetchall():
        return []

    async def execute(query, params):
        assert "WHERE owner_id=%s" in query
        assert "strpos" in query
        calls.append(params)
        return SimpleNamespace(fetchall=fetchall)

    @asynccontextmanager
    async def transaction(principal):
        assert principal == owner
        yield SimpleNamespace(execute=execute)

    app.state.database = SimpleNamespace(
        authenticate=authenticate, transaction=transaction
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://studio",
        headers={"Authorization": "Bearer " + "a" * 43},
    ) as client:
        path = "/api/v1/graphs"
        start = "2026-12-05T00:00:00Z"
        end = "2026-12-06T00:00:00Z"
        for invalid in (
            {"created_from": start, "created_before": start},
            {"created_from": start[:-1]},
            {"status": "unknown"},
            {"policy": "shadow"},
            {"task": "  "},
            {"limit": 51},
            {"offset": 10001},
        ):
            assert (await client.get(path, params=invalid)).status_code == 422
        assert not calls
        response = await client.get(
            path,
            params={
                "task": "100%_literal",
                "status": "completed",
                "policy": "capability",
                "created_from": start,
                "created_before": end,
                "limit": 21,
                "offset": 20,
            },
        )
        assert response.status_code == 200
        assert calls == [
            (
                owner,
                "completed",
                "completed",
                "capability",
                "capability",
                datetime.fromisoformat(start),
                datetime.fromisoformat(start),
                datetime.fromisoformat(end),
                datetime.fromisoformat(end),
                "100%_literal",
                "100%_literal",
                21,
                20,
            )
        ]
