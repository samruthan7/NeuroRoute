import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from backend.app.adapters.contracts import ExecutionContext
from backend.app.adapters.ollama import Ollama
from backend.app.adapters.registry import create_registry
from backend.app.config import LocalSettings
from backend.app.execution.runs import Runs
from backend.app.routing import artifacts
from backend.app.routing.contracts import RoutingRequest
from backend.app.routing.service import Routing
from backend.app.routing.submission import preview
from backend.app.schemas import GenerationInput, RunBudgetV1, RunRequestV1


def test_deployment_artifacts_and_corruption(tmp_path: Path) -> None:
    config, classifier, latency = artifacts.load()
    assert config["selected_probability"] == "raw"
    assert classifier.named_steps["features"]
    assert latency.warm
    with pytest.raises(FileNotFoundError):
        artifacts.load(tmp_path)
    path = tmp_path / "phase2c" / "v1" / "policy-config.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"untrusted")
    with pytest.raises(ValueError, match="artifact_checksum_mismatch"):
        artifacts.load(tmp_path)


def test_routing_request_does_not_accept_owner_or_invalid_budgets() -> None:
    for field in (
        {"owner": str(uuid4())},
        {"max_output_tokens": 257},
        {"max_compute": -1},
        {"max_latency_ms": 99},
        {"allowed_routes": []},
        {"allowed_routes": ["minilm"]},
    ):
        with pytest.raises(ValidationError):
            RoutingRequest.model_validate({"text": "test", **field})


@pytest.fixture
async def routing(tmp_path: Path):
    calls = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        model = {
            "name": "qwen2.5:1.5b",
            "digest": "65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b",
        }
        if request.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        model,
                        {
                            "name": "qwen2.5:7b",
                            "digest": "845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e",
                        },
                    ]
                },
            )
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [model]})
        data = json.loads(request.content)
        assert data["options"]["num_predict"] == 2
        return httpx.Response(
            200,
            json={
                "model": data["model"],
                "done": True,
                "response": "42",
                "eval_count": 3,
            },
        )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434", transport=httpx.MockTransport(respond)
    ) as client:
        ollama = Ollama(LocalSettings(_env_file=None), client, tmp_path / "pending")
        db = AsyncMock()
        runs = Runs(db, ollama)
        yield Routing(runs, create_registry(ollama), frozenset()), calls
        await runs.close()
        await ollama.close()


async def test_preview_shadow_without_provider_execution(routing) -> None:
    service, calls = routing
    request = RoutingRequest(text="Return 42", mode="shadow")
    decision = await preview(
        service, uuid4(), request, asyncio.get_running_loop().time()
    )
    assert decision.policy == "capability"
    assert decision.decision.selected == "qwen-fast"
    assert decision.shadow is not None
    assert decision.agrees == (decision.shadow.selected == decision.decision.selected)
    assert decision.runtime.resident_models == ["qwen2.5:1.5b"]
    assert calls == ["/api/tags", "/api/ps"]


async def test_degraded_champion_and_budget(routing) -> None:
    service, _ = routing
    service.error = "artifact_missing"
    decision = await service.select(
        RoutingRequest(text="Return 42", mode="shadow", max_compute=0),
        asyncio.get_running_loop().time() + 10,
    )
    assert decision.shadow_error == "artifact_missing"
    assert decision.decision.selected is None
    assert (
        "COMPUTE_BUDGET_EXCEEDED"
        in decision.decision.candidates["qwen-fast"].reason_codes
    )
    assert not service.status().learned_available


async def test_dispatch_deadline_waits_without_provider_call(routing) -> None:
    service, calls = routing
    runs = service.runs
    budget = RunBudgetV1(deadline_seconds=0.1)
    request = RunRequestV1(component="qwen-fast", input={"text": "42"}, budget=budget)
    revalidate = AsyncMock(return_value=True)
    async with runs.dispatch_lock:
        await runs.execute(
            uuid4(),
            uuid4(),
            request,
            GenerationInput(text="42"),
            service.registry.get("qwen-fast"),
            asyncio.get_running_loop().time(),
            0,
            "test",
            revalidate,
        )
    result = runs.database.finish.call_args.args[2]
    assert result.attempts[0].error_code == "deadline"
    assert not calls
    revalidate.assert_not_awaited()


async def test_provider_output_over_limit_is_discarded(routing) -> None:
    service, calls = routing
    result = await service.runs.ollama.execute(
        GenerationInput(text="42"),
        ExecutionContext(
            asyncio.get_running_loop().time() + 5,
            RunBudgetV1(max_output_tokens=2),
            max_attempts=1,
        ),
        "qwen2.5:1.5b",
    )
    assert result.output is None
    assert result.attempts[0].error_code == "resource_limit"
    assert calls.count("/api/generate") == 1


async def test_stale_residency_is_excluded_from_prediction(
    routing, monkeypatch
) -> None:
    from backend.app.routing import service as implementation

    service, _ = routing
    monkeypatch.setattr(implementation, "OBSERVATION_MAX_AGE_SECONDS", -1)
    decision = await service.select(
        RoutingRequest(text="Return 42"),
        asyncio.get_running_loop().time() + 5,
    )
    assert decision.runtime.residency == "stale"
    assert decision.decision.observed_residency is None
    assert "STALE_RESIDENCY" in decision.decision.reason_codes
    assert "UNKNOWN_RESIDENCY" in decision.decision.candidates["qwen-fast"].reason_codes


async def test_predispatch_revision_executes_only_revised_component(routing) -> None:
    from datetime import UTC, datetime

    from backend.app.adapters.contracts import Component
    from backend.app.schemas import Attempt, GenerationOutput, NodeResultV1, Timing

    service, calls = routing
    runs = service.runs
    now = datetime.now(UTC)
    result = NodeResultV1(
        output=GenerationOutput(answer="42", stop_reason=None),
        attempts=[
            Attempt(
                status="completed",
                timing=Timing(started_at=now, finished_at=now, wall_ms=0),
            )
        ],
    )
    dispatched = AsyncMock(return_value=result)
    revised = Component(
        "qwen-strong",
        "ollama",
        "generation",
        GenerationInput,
        GenerationOutput,
        dispatched,
    )
    value = GenerationInput(text="42")
    revalidate = AsyncMock(return_value=(revised, value))
    await runs.execute(
        uuid4(),
        uuid4(),
        RunRequestV1(component="qwen-fast", input={"text": "42"}),
        value,
        service.registry.get("qwen-fast"),
        asyncio.get_running_loop().time(),
        0,
        "test",
        revalidate,
    )
    assert not calls
    revalidate.assert_awaited_once()
    dispatched.assert_awaited_once()
    assert dispatched.await_args.args[1].max_attempts == 1
    assert runs.database.finish.call_args.args[2].output.answer == "42"
