"""Exercise authenticated-read recovery against an already running live API."""

import asyncio
import os
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from backend.app.adapters.registry import create_registry
from backend.app.config import Settings
from backend.app.persistence.database import Database
from backend.app.persistence.graphs import GraphStore
from ml.evaluate.phase4_recovery import recover, seed

pytestmark = pytest.mark.skipif(
    os.environ.get("NEUROROUTE_PHASE4_LIVE_TESTS") != "1",
    reason="requires the running restricted development API",
)


@pytest.mark.parametrize("case", ["B", "C", "D", "E", "F", "F-committed"])
def test_live_recovery_from_committed_journal_prefix(case):
    async def run():
        settings = Settings()
        database = Database(settings)
        owner = await database.authenticate(
            Path(".runtime/isolation-a.token").read_text().strip()
        )
        assert owner
        store = GraphStore(database)

        async def no_fixture_dispatch(*args, **kwargs):
            raise AssertionError("seed compiler cannot dispatch")

        registry = create_registry(
            SimpleNamespace(settings=settings, execute=no_fixture_dispatch)
        )
        graph, key, request = await seed(store, owner, registry, case)
        async with httpx.AsyncClient(trust_env=False, timeout=100) as client:
            await recover(client, store, owner, graph, key, request, case)

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(run())
