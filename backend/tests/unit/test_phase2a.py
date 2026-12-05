from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from backend.app.adapters.symbolic_worker import compute
from backend.app.schemas import AttemptSnapshotV1, RunSnapshotV1
from ml.collect import phase2a
from ml.collect.pilot import execute
from ml.collect.pilot import manifest as pilot_manifest
from ml.collect.pilot import score as old_score
from ml.evaluate.phase2a import oracle
from ml.evaluate.pilot_audit import corrected_score
from ml.prepare.phase2a import (
    DATA,
    DEVELOPMENT,
    HELD_OUT,
    MANIFEST,
    SPLITS,
    Task,
    build,
    check_tasks,
    checksum,
    load_development,
    make_dataset,
    read_rows,
    validate,
)


def test_frozen_dataset_rebuild_is_byte_identical(tmp_path: Path) -> None:
    build(tmp_path)
    for name in (MANIFEST, DEVELOPMENT, HELD_OUT, SPLITS):
        assert checksum(tmp_path / name) == checksum(DATA / name)
    result = validate(tmp_path)
    assert result["splits"] == {"train": 90, "validation": 30, "test": 30}
    assert result["development_gate"] == {"train": 35, "validation": 15}
    assert result["groups"] == 30


def test_group_and_prompt_leakage_are_rejected() -> None:
    tasks = make_dataset()
    wrong_split = tasks.copy()
    wrong_split[0] = tasks[0].model_copy(update={"split": "test"})
    with pytest.raises(ValueError):
        check_tasks(wrong_split)
    other = next(i for i, t in enumerate(tasks) if t.split != tasks[0].split)
    duplicate = tasks.copy()
    duplicate[other] = tasks[other].model_copy(update={"prompt": tasks[0].prompt})
    with pytest.raises(ValueError):
        check_tasks(duplicate)


def test_development_loader_never_opens_the_held_out_task_file(tmp_path: Path) -> None:
    build(tmp_path)
    (tmp_path / HELD_OUT).unlink()
    _, rows = load_development(tmp_path)
    assert len(rows) == 50
    assert all(row.split != "test" for row in rows)
    assert all(count == 5 for count in Counter(row.group for row in rows).values())


def test_corrupted_dataset_bytes_are_rejected(tmp_path: Path) -> None:
    build(tmp_path)
    with (tmp_path / DEVELOPMENT).open("ab") as artifact:
        artifact.write(b"\n")
    with pytest.raises(ValueError, match="Checksum mismatch"):
        load_development(tmp_path)


def test_registered_math_payloads_match_independent_development_keys() -> None:
    _, tasks = load_development()
    eligible = [task for task in tasks if task.symbolic]
    assert len(eligible) == 15
    for task in eligible:
        assert task.symbolic is not None
        result = compute(task.symbolic.operation, task.symbolic.expression)
        assert (result[0] if isinstance(result, list) else result) == task.expected


def test_unsupported_task_cannot_enable_symbolic() -> None:
    _, tasks = load_development()
    unsupported = next(t for t in tasks if t.category == "classification")
    values = unsupported.model_dump()
    values["symbolic"] = {"operation": "arithmetic", "expression": "3+4"}
    with pytest.raises(ValidationError, match="Invalid symbolic eligibility"):
        Task.model_validate(values)


def test_pilot_corrections_preserve_strict_requested_formats() -> None:
    tasks = {task.id: task for task in pilot_manifest().tasks}

    def response(answer: str) -> dict[str, Any]:
        return {"status": "completed", "result": {"answer": answer}}

    fraction = tasks["math-03"]
    for wrong in ("10/16", "0.625"):
        assert old_score(fraction, response(wrong))[0] == 1
        assert corrected_score(fraction, response(wrong))[0] == 0
    assert corrected_score(fraction, response("5/8"))[0] == 1
    assert corrected_score(fraction, response("3/8 + 1/4 = 5/8"))[0] == 0
    integer = tasks["math-02"].model_copy(update={"expected": "5"})
    assert old_score(integer, response(".5"))[0] == 1
    assert corrected_score(integer, response(".5"))[0] == 0
    element = tasks["text-03"]
    assert old_score(element, response("NA"))[0] == 1
    assert corrected_score(element, response("NA"))[0] == 0
    assert corrected_score(element, response("Na"))[0] == 1
    assert corrected_score(tasks["doc-02"], response("11:00"))[0] == 0


def mock_configs() -> dict[str, phase2a.RouteConfig]:
    return {
        "qwen-fast": phase2a.RouteConfig(
            id="qwen-fast",
            version="1",
            model="qwen2.5:1.5b",
            model_digest="fast",
            config_digest="fast-cfg",
            prompt_version="concise-v1",
        ),
        "qwen-strong": phase2a.RouteConfig(
            id="qwen-strong",
            version="1",
            model="qwen2.5:7b",
            model_digest="strong",
            config_digest="strong-cfg",
            prompt_version="concise-v1",
        ),
        "symbolic": phase2a.RouteConfig(
            id="symbolic",
            version="1",
            model=None,
            model_digest=None,
            config_digest="sym-cfg",
            prompt_version=None,
        ),
    }


def simulated_run(
    config: phase2a.RouteConfig, answer: str, *, failed: bool = False
) -> tuple[dict, list]:
    now = datetime.now(UTC).isoformat()
    run_id = str(uuid4())
    status = "failed" if failed else "completed"
    result = (
        {"result": [answer]}
        if config.id == "symbolic"
        else {"answer": answer, "stop_reason": "stop"}
    )
    code = "deadline" if failed else None
    run = {
        "id": run_id,
        "component_id": config.id,
        "component_version": config.version,
        "configuration_digest": config.config_digest,
        "prompt_version": config.prompt_version,
        "status": status,
        "result": None if failed else result,
        "error_code": code,
        "created_at": now,
        "started_at": now,
        "finished_at": now,
        "run_wall_ms": 15,
    }
    return run, [
        {
            "run_id": run_id,
            "attempt_number": 1,
            "status": status,
            "error_code": code,
            "telemetry": {
                "started_at": now,
                "finished_at": now,
                "wall_ms": 10,
                "model": config.model,
                "model_digest": config.model_digest,
            },
        }
    ]


def test_scoring_does_not_extract_correct_numbers_from_explanations() -> None:
    _, tasks = load_development()
    numeric = next(t for t in tasks if t.symbolic)
    config = mock_configs()["qwen-fast"]
    right = simulated_run(config, numeric.expected)[0]
    assert phase2a.score(numeric, RunSnapshotV1.model_validate(right)) is True
    explanation = simulated_run(config, f"x = {numeric.expected}")[0]
    assert phase2a.score(numeric, RunSnapshotV1.model_validate(explanation)) is False
    passage = next(t for t in tasks if t.scorer == "citation")
    answer_without_citation = passage.expected.split(" [")[0]
    missing_citation = simulated_run(config, answer_without_citation)[0]
    assert (
        phase2a.score(passage, RunSnapshotV1.model_validate(missing_citation)) is False
    )


def test_resumes_without_reexecuting_terminal_attempts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    manifest, dev = load_development()
    eligible = next(t for t in dev if t.symbolic)
    ineligible = next(t for t in dev if t.category == "classification")
    tasks = [eligible, ineligible]
    configs = mock_configs()
    checkpoint_path = tmp_path / "outcomes.jsonl"
    calls: list[str] = []
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".runtime").mkdir()
    monkeypatch.setattr(phase2a, "load_development", lambda: (manifest, tasks))
    monkeypatch.setattr(phase2a, "route_configs", lambda _client: configs)

    def interrupted_execute(
        client: httpx.Client, route: str, prompt: str, key: str, **kwargs: Any
    ) -> tuple[dict, list]:
        assert key not in calls
        task = next(t for t in tasks if t.prompt == prompt)
        if len(calls) == 2 and not checkpoint_path.with_suffix(".ready").exists():
            raise TimeoutError
        if route == "symbolic":
            assert task.symbolic is not None
            assert kwargs["component_input"] == task.symbolic.model_dump()
        assert "expected" not in kwargs
        calls.append(key)
        return simulated_run(configs[route], task.expected, failed=len(calls) == 1)

    monkeypatch.setattr(phase2a, "execute", interrupted_execute)
    with httpx.Client() as client:
        with pytest.raises(TimeoutError):
            phase2a.collect(client, checkpoint_path)
        assert len(read_rows(checkpoint_path)) == 2
        checkpoint_path.with_suffix(".ready").touch()
        assert phase2a.collect(client, checkpoint_path) == (4, 2)
        previous = checksum(checkpoint_path)
        assert phase2a.collect(client, checkpoint_path) == (0, 6)
        assert checksum(checkpoint_path) == previous
    assert len(calls) == 5
    rows = phase2a.checkpoint(checkpoint_path, manifest, tasks, configs)
    assert Counter(row.evaluation for row in rows.values()) == {
        "correct": 4,
        "execution_failed": 1,
        "ineligible": 1,
    }
    panel = {
        t.id: {route: rows[f"{t.id}/{route}"] for route in phase2a.CANDIDATES}
        for t in tasks
    }
    results = oracle(panel)
    assert results["llm_pair_counts"]["missing_binary_label"] == 1
    assert results["any_eligible_route_correct"] == 2
    with checkpoint_path.open("a", encoding="utf-8") as file:
        file.write(checkpoint_path.read_text(encoding="utf-8").splitlines()[0] + "\n")
    with pytest.raises(ValueError, match="duplicate checkpoint"):
        phase2a.checkpoint(checkpoint_path, manifest, tasks, configs)


def test_outcome_rejects_invalid_measurements_and_missing_labels() -> None:
    manifest, dev = load_development()
    task = dev[0]
    config = mock_configs()["qwen-fast"]
    run, attempts = simulated_run(config, task.expected)
    data = {
        "manifest_sha256": manifest,
        "config": config,
        "key": phase2a.identity(manifest, task, config),
        "task_id": task.id,
        "group": task.group,
        "split": task.split,
        "category": task.category,
        "eligibility": "eligible",
        "evaluation": "correct",
        "correct": True,
        "run": run,
        "attempts": attempts,
        "collector_seconds": 0.1,
    }
    phase2a.Outcome.model_validate(data)
    with pytest.raises(ValidationError, match="missing output, label or telemetry"):
        phase2a.Outcome.model_validate({**data, "correct": None})
    attempts[0]["telemetry"]["wall_ms"] = -1
    assert AttemptSnapshotV1.model_validate(attempts[0]).telemetry.wall_ms == -1
    with pytest.raises(ValidationError, match="Invalid attempt telemetry"):
        phase2a.Outcome.model_validate(data)


def test_transport_replay_reuses_the_same_idempotency_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = mock_configs()["symbolic"]
    run, attempts = simulated_run(config, "10")
    keys: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            keys.append(request.headers["Idempotency-Key"])
            if len(keys) == 1:
                raise httpx.ReadTimeout("Simulated lost response")
            return httpx.Response(202, json={"run_id": run["id"]})
        if request.url.path.endswith("/telemetry"):
            return httpx.Response(200, json={"attempts": attempts})
        return httpx.Response(200, json=run)

    monkeypatch.setattr("ml.collect.pilot.time.sleep", lambda _seconds: None)
    with httpx.Client(
        base_url="http://localhost", transport=httpx.MockTransport(handler)
    ) as client:
        result, evidence = execute(
            client,
            "symbolic",
            "",
            "stable-id",
            component_input={"operation": "arithmetic", "expression": "4+6"},
        )
    assert keys == ["stable-id", "stable-id"]
    assert result["result"] == {"result": ["10"]}
    assert len(evidence) == 1
