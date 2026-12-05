import json
from hashlib import sha256
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.api import benchmarks as benchmark_api
from benchmarks.runner.phase5a import ExecutionTask, run
from benchmarks.runner.phase5a_audit import audit
from benchmarks.runner.phase5a_checkpoint import Journal
from benchmarks.runner.phase5a_project import project
from ml.evaluate.phase5a_score import score
from ml.evaluate.phase5a_statistics import Pair, paired_summary
from ml.prepare.phase2a import DEVELOPMENT, MANIFEST, SPLITS, build


def test_metadata_audit_works_without_held_out_file(tmp_path):
    frozen = tmp_path / "frozen"
    build(frozen)
    visible = tmp_path / "visible"
    visible.mkdir()
    for name in (DEVELOPMENT, MANIFEST, SPLITS):
        (visible / name).write_bytes((frozen / name).read_bytes())
    result = audit(visible)
    assert result["task_counts"] == {"train": 90, "validation": 30, "test": 30}
    assert result["family_counts"] == {"train": 18, "validation": 6, "test": 6}


def test_paired_bootstrap_and_discordance():
    rows = [
        Pair("a", False, True, 100, 50, 1, 0),
        Pair("b", False, True, 200, 100, 1, 0),
    ]
    summary = paired_summary(rows, replicates=100)
    assert summary == paired_summary(rows, replicates=100)
    assert summary["effects"]["latency_difference_ms"] == -75
    assert summary["group_bootstrap_95_percent"]["latency_reduction"] == [0.5, 0.5]
    assert summary["group_bootstrap_95_percent"]["strong_call_reduction"] == [1, 1]
    assert summary["mcnemar_exact_descriptive_p"] == 0.5


def test_undefined_reduction_stays_unavailable():
    rows = [
        Pair("a", False, False, 100, 100, 0, 0),
        Pair("b", True, True, 100, 100, 0, 0),
    ]
    summary = paired_summary(rows, replicates=100)
    assert summary["defined_draws"]["strong_call_reduction"] == 0
    assert summary["group_bootstrap_95_percent"]["strong_call_reduction"] is None
    assert summary["mcnemar_exact_descriptive_p"] == 1


def test_missing_latency_keeps_accuracy_and_invocation_pairs():
    rows = [
        Pair("a", False, True, 100, 50, 1, 0),
        Pair("b", True, True, 200, None, 1, 0),
    ]
    summary = paired_summary(rows, replicates=100)
    assert summary["latency_pairs"] == 1
    assert summary["effects"]["accuracy_difference"] == 0.5
    assert summary["effects"]["strong_call_reduction"] == 1
    assert summary["effects"]["latency_reduction"] == 0.5
    assert summary["group_bootstrap_95_percent"]["latency_reduction"] is None


def test_checkpoint_preserves_pending_and_terminal_outcomes(tmp_path):
    path = tmp_path / "journal.sqlite"
    journal = Journal(path, "manifest-a")
    assert journal.reserve("B/task", "original-key")
    journal.close()

    journal = Journal(path, "manifest-a")
    assert journal.pending() == {"B/task": "original-key"}
    assert not journal.reserve("B/task", "other-key")
    journal.finish("B/task", {"status": "failed"})
    journal.finish("B/task", {"status": "failed"})
    assert not journal.pending()
    with pytest.raises(ValueError, match="cannot replace"):
        journal.finish("B/task", {"status": "completed"})
    journal.close()
    with pytest.raises(ValueError, match="another manifest"):
        Journal(path, "manifest-b")


@pytest.mark.parametrize("uncertain", [False, True])
def test_runner_submits_label_free_and_resumes(tmp_path, monkeypatch, uncertain):
    dataset = tmp_path / "dataset"
    build(dataset)
    source = project(dataset)
    task = ExecutionTask.model_validate_json(source.splitlines()[0])
    with pytest.raises(ValidationError):
        ExecutionTask.model_validate(dict(task.model_dump(), expected="label"))
    inputs = tmp_path / "inputs.jsonl"
    inputs.write_bytes(source)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "population": "development",
                "execution_tasks_sha256": sha256(source).hexdigest(),
                "order": [{"task": task.id, "policy": "A"}],
                "documents": {},
            }
        )
    )
    checkpoint = tmp_path / "outcomes.sqlite"
    submissions = []
    monkeypatch.setattr("benchmarks.runner.phase5a.time.sleep", lambda _: None)

    def serve(request):
        if request.method == "POST":
            payload = json.loads(request.content)
            assert payload["input"] == {"text": task.prompt}
            submissions.append(request.headers["Idempotency-Key"])
            if uncertain and len(submissions) == 1:
                return httpx.Response(503)
            return httpx.Response(202, json={"run_id": "run-1"})
        if request.url.path.endswith("/telemetry"):
            return httpx.Response(200, json={"attempts": []})
        return httpx.Response(
            200, json={"status": "completed", "result": {"answer": "probe"}}
        )

    with httpx.Client(transport=httpx.MockTransport(serve)) as api:
        run(api, manifest, inputs, checkpoint)
        run(api, manifest, inputs, checkpoint)
    assert len(submissions) == (2 if uncertain else 1)
    assert len(set(submissions)) == 1
    journal = Journal(
        checkpoint, sha256(manifest.read_bytes()).hexdigest(), read_only=True
    )
    try:
        outcome = journal.outcomes()[f"A/{task.id}"]
        assert outcome["submission_reconciled"] is uncertain
        assert ("observed_wall_ms" in outcome) is (not uncertain)
    finally:
        journal.close()
    assert score(manifest, checkpoint, dataset)[0]["status"] == "completed"


def test_scoring_does_not_open_corpus_before_durable_outcomes(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"population": "test", "order": [{"task": "probe", "policy": "A"}]})
    )
    checkpoint = tmp_path / "outcomes.sqlite"
    journal = Journal(checkpoint, sha256(manifest.read_bytes()).hexdigest())
    journal.reserve("A/probe", "key")
    journal.close()
    with pytest.raises(ValueError, match="must be durable"):
        score(manifest, checkpoint, tmp_path / "nonexistent-dataset")


def test_benchmark_publication_requires_owner_and_rejects_raw_data(
    tmp_path, monkeypatch
):
    owner, other, benchmark_id = uuid4(), uuid4(), uuid4()
    app = FastAPI()
    app.include_router(benchmark_api.router, prefix="/api/v1")
    monkeypatch.setattr(benchmark_api, "PUBLICATIONS", tmp_path)

    class FakeDatabase:
        async def authenticate(self, token):
            return {"a" * 43: owner, "b" * 43: other}.get(token)

    app.state.database = FakeDatabase()
    directory = tmp_path / str(owner)
    directory.mkdir()
    publication = {
        "id": str(benchmark_id),
        "provenance": {
            "dataset": "synthetic",
            "rubric": "synthetic",
            "protocol_sha256": "1" * 64,
            "result_sha256": "2" * 64,
            "configuration_sha256": "3" * 64,
        },
        "policies": {},
        "comparisons": [],
        "pareto_policies": [],
        "limitations": [],
    }
    path = directory / f"{benchmark_id}.json"
    path.write_text(json.dumps(publication))
    endpoint = f"/api/v1/benchmarks/{benchmark_id}"
    with TestClient(app) as api:
        assert api.get(endpoint).status_code == 401
        primary = {"Authorization": f"Bearer {'a' * 43}"}
        assert api.get(endpoint, headers=primary).json() == publication
        assert (
            api.get(
                endpoint, headers={"Authorization": f"Bearer {'b' * 43}"}
            ).status_code
            == 404
        )
        path.write_text(json.dumps({**publication, "expected": "private test key"}))
        response = api.get(endpoint, headers=primary)
        assert response.status_code == 503
        assert "private test key" not in response.text
