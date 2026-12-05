import asyncio
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from backend.app.adapters.contracts import ExecutionContext, Registry
from backend.app.adapters.ollama import (
    Ollama,
    extract_usage,
    parse_embeddings,
    parse_generation,
)
from backend.app.adapters.registry import create_registry
from backend.app.adapters.symbolic import Symbolic
from backend.app.config import LocalSettings, MigrationSettings, Settings
from backend.app.execution.guard import ProcessGuard
from backend.app.schemas import GenerationInput, RunBudgetV1, SymbolicInput, Timing
from ml.collect.pilot import manifest, score


def test_invalid_settings_and_secret_redaction() -> None:
    with pytest.raises(ValidationError) as err:
        Settings(_env_file=None, database_url="postgresql://admin:fake-secret@db/db")
    assert "fake-secret" not in str(err.value)
    with pytest.raises(ValidationError):
        LocalSettings(_env_file=None, ollama_concurrency=2)
    with pytest.raises(ValidationError):
        LocalSettings(_env_file=None, ollama_base_url="http://example.test:11434")
    settings = MigrationSettings(
        _env_file=None,
        migration_database_url="postgresql://admin:fake-secret@db/db",
    )
    assert "fake-secret" not in repr(settings)
    assert settings.migration_database_url.get_secret_value().endswith(
        "sslmode=require"
    )


def test_registry_contracts(tmp_path: Path) -> None:
    async_client = httpx.AsyncClient()
    ollama = Ollama(LocalSettings(_env_file=None), async_client, tmp_path / "pending")
    registry = create_registry(ollama)
    assert set(registry.components) == {
        "qwen-fast",
        "qwen-strong",
        "minilm",
        "symbolic",
    }
    assert all(
        item["version"] == "1" and item["output_schema"] for item in registry.describe()
    )
    item = registry.get("qwen-fast")
    with pytest.raises(ValidationError):
        item.input_schema.model_validate({"text": "  "})
    with pytest.raises(ValueError):
        Registry([item, item])


def test_generation_parser_and_measured_throughput() -> None:
    model = "qwen2.5:1.5b"
    assert (
        parse_generation(
            {"model": model, "done": True, "response": " 42 "}, model
        ).answer
        == "42"
    )
    with pytest.raises(ValueError):
        parse_generation({"model": model, "done": False, "response": "42"}, model)
    now = datetime.now(UTC)
    timing = Timing(started_at=now, finished_at=now, wall_ms=0)
    extract_usage(
        timing,
        {"eval_count": 30, "eval_duration": 500_000_000, "prompt_eval_count": True},
        generation=True,
    )
    assert timing.generation_tokens_per_second == 60
    assert timing.input_tokens is None
    assert timing.load_ns is None
    assert timing.missing_reason is not None


@pytest.mark.parametrize(
    "vector", [[0] * 383, [True] * 384, [float("inf")] * 384, ["0"] * 384]
)
def test_embedding_invalid_dimensions_or_values(vector: list) -> None:
    with pytest.raises(ValueError):
        parse_embeddings({"model": "mini", "embeddings": [vector]}, "mini", 1)


def test_embedding_valid_batch() -> None:
    result = parse_embeddings(
        {"model": "mini", "embeddings": [[0.1] * 384] * 2}, "mini", 2
    )
    assert result.dimensions == 384
    assert len(result.vectors) == 2


def test_exclusive_process_guard(tmp_path: Path) -> None:
    with ProcessGuard(tmp_path), pytest.raises(RuntimeError), ProcessGuard(tmp_path):
        pytest.fail("Second dispatcher acquired the lock")
    with ProcessGuard(tmp_path):
        pass


class MockOllamaHTTP:
    """Deterministic HTTP mock used solely for adapter unit tests."""

    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.active = 0
        self.generation_calls = 0
        self.fail_first = False
        self.models = [
            {"name": "qwen2.5:1.5b", "digest": "fast"},
            {"name": "qwen2.5:7b", "digest": "strong"},
            {"name": "all-minilm:l6-v2", "digest": "embedding"},
        ]

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/api/tags", "/api/ps"}:
            return httpx.Response(200, json={"models": self.models})
        self.generation_calls += 1
        if self.fail_first and self.generation_calls == 1:
            return httpx.Response(503)
        self.active += 1
        assert self.active == 1
        try:
            self.started.set()
            await self.release.wait()
            if request.url.path == "/api/embed":
                return httpx.Response(
                    200,
                    json={
                        "model": "all-minilm:l6-v2",
                        "embeddings": [[0.1] * 384],
                    },
                )
            import json

            body = json.loads(request.content)
            return httpx.Response(
                200, json={"model": body["model"], "done": True, "response": "42"}
            )
        finally:
            self.active -= 1


def execution(seconds: float = 5) -> ExecutionContext:
    return ExecutionContext(asyncio.get_running_loop().time() + seconds, RunBudgetV1())


@pytest.mark.parametrize("cancel", [False, True])
async def test_deadline_or_cancellation_keeps_provider_gate(
    tmp_path: Path, cancel: bool
) -> None:
    mock = MockOllamaHTTP()
    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(mock),
    ) as client:
        ollama = Ollama(LocalSettings(_env_file=None), client, tmp_path / "pending")
        pending = asyncio.create_task(
            ollama.execute(
                GenerationInput(text="First"),
                execution(2 if cancel else 0.05),
                "qwen2.5:1.5b",
            )
        )
        await asyncio.wait_for(mock.started.wait(), 1)
        if cancel:
            pending.cancel()
        result = await pending
        assert result.attempts[0].error_code == ("cancelled" if cancel else "deadline")
        result = await ollama.execute(
            GenerationInput(text="Second"),
            execution(),
            "qwen2.5:7b",
        )
        assert result.attempts[0].error_code == "provider_busy"
        assert mock.generation_calls == 1
        mock.release.set()
        await ollama.close()
        assert not ollama.marker.exists()


async def test_serial_generation_and_embeddings_with_bounded_retry(
    tmp_path: Path,
) -> None:
    from backend.app.schemas import EmbeddingInput

    mock = MockOllamaHTTP()
    mock.fail_first = True
    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(mock),
    ) as client:
        ollama = Ollama(LocalSettings(_env_file=None), client, tmp_path / "pending")
        first = asyncio.create_task(
            ollama.execute(
                GenerationInput(text="One"),
                execution(),
                "qwen2.5:1.5b",
            )
        )
        await asyncio.wait_for(mock.started.wait(), 1)
        second = asyncio.create_task(
            ollama.execute(
                EmbeddingInput(texts=["Two"]),
                execution(),
                "all-minilm:l6-v2",
            )
        )
        await asyncio.sleep(0)
        assert mock.generation_calls == 2
        mock.release.set()
        generation, embedding = await asyncio.gather(first, second)
        assert [a.status for a in generation.attempts] == ["failed", "completed"]
        assert generation.attempts[1].timing.retry_count == 1
        assert embedding.attempts[0].status == "completed"
        assert mock.generation_calls == 3


@pytest.mark.parametrize(
    ("operation", "expression", "answer", "error"),
    [
        ("arithmetic", "5 / 8 + 1 / 8", "3/4", None),
        ("simplify", "(x**2-1)/(x-1)", "x + 1", None),
        ("solve", "3*x+5=26", ["7"], None),
        ("differentiate", "2*x**3", "6*x**2", None),
        ("integrate", "2*x", "x**2", None),
        ("arithmetic", "2**100", None, "resource_limit"),
        ("arithmetic", "open('example')", None, "invalid_expression"),
        ("arithmetic", "1/0", None, "invalid_expression"),
    ],
)
async def test_symbolic_contract(operation, expression, answer, error) -> None:
    result = await Symbolic().execute(
        SymbolicInput(operation=operation, expression=expression),
        execution(),
    )
    assert result.attempts[-1].error_code == error
    assert (result.output.model_dump()["result"] if result.output else None) == answer


async def test_symbolic_queue_deadline() -> None:
    result = await Symbolic().execute(
        SymbolicInput(operation="arithmetic", expression="1+1"),
        execution(0),
    )
    assert result.attempts[0].error_code == "deadline"


async def test_invalid_generation_preserves_available_measurements(
    tmp_path: Path,
) -> None:
    mock = MockOllamaHTTP()

    async def handle(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return await mock(request)
        return httpx.Response(
            200,
            json={
                "model": "qwen2.5:1.5b",
                "done": True,
                "response": [],
                "eval_count": 7,
                "eval_duration": 100_000_000,
            },
        )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handle),
    ) as client:
        adapter = Ollama(LocalSettings(_env_file=None), client, tmp_path / "pending")
        result = await adapter.execute(
            GenerationInput(text="Question"), execution(), "qwen2.5:1.5b"
        )
    assert result.attempts[0].error_code == "invalid_output"
    assert result.attempts[0].timing.output_tokens == 7
    assert result.attempts[0].timing.generation_tokens_per_second == 70


def test_pilot_groups_and_rubric() -> None:
    data = manifest()
    assert len(data.tasks) == 10
    assert {task.category for task in data.tasks} == {"text_qa", "math", "document_qa"}
    assert len({task.group for task in data.tasks}) == 10
    task = next(task for task in data.tasks if task.expected == "5/8")
    assert score(task, {"status": "completed", "result": {"answer": "0.625."}}) == (
        1,
        "scored",
    )
    assert score(task, {"status": "failed"}) == (0, "execution_failed")
    document = next(task for task in data.tasks if task.expected == "14 [L1]")
    assert score(
        document, {"status": "completed", "result": {"answer": "14 [L2]"}}
    ) == (0, "scored")
    assert score(
        document, {"status": "completed", "result": {"answer": "14 [L1]."}}
    ) == (1, "scored")
