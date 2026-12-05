"""Phase 2C development isolation and routing contracts."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.dummy import DummyClassifier
from threadpoolctl import threadpool_limits

from ml.evaluate import phase2c
from ml.evaluate.phase2c_estimators import logits, oof, sigmoid
from ml.evaluate.phase2c_policy import (
    PROFILES,
    Estimate,
    Request,
    Weights,
    decide,
    features,
    frontier,
)
from ml.prepare import phase2a
from ml.train import phase2b, phase2b_data

ROOT = Path("artifacts/phase2c/v1")
BOTH = frozenset({"qwen-fast", "qwen-strong"})


def request(**changes):
    return Request(text="What is 2 + 2?", available=BOTH, **changes)


def predictions():
    return {
        "qwen-fast": Estimate(
            correctness=0.5,
            latency=900,
            budget_latency=1200,
            compute=2,
            condition="warm",
        ),
        "qwen-strong": Estimate(
            correctness=0.8,
            latency=1800,
            budget_latency=2100,
            compute=7,
            condition="peer-switch",
        ),
    }


def test_utility_deterministic_and_reason_codes():
    values = predictions()
    first = decide(request(), values, PROFILES["balanced"], 1000, 10)
    second = decide(
        request(), dict(reversed(list(values.items()))), PROFILES["balanced"], 1000, 10
    )
    assert first == second
    assert first["selected"] == "qwen-strong"
    assert first["candidates"]["qwen-fast"]["utility"] == pytest.approx(
        0.5 - 0.12 * 0.9 - 0.06 * 0.2
    )
    assert first["candidates"]["qwen-strong"]["switch_required"]
    assert "UNKNOWN_RESIDENCY" in first["candidates"]["qwen-fast"]["reason_codes"]
    assert first["selection_utility_margin"] > 0


def test_frontier_ties_and_dominance():
    assert frontier(
        {
            "qwen-fast": (0.8, -90, -2),
            "qwen-strong": (0.8, -90, -2),
            "symbolic": (0.7, -110, -3),
        }
    ) == ("qwen-fast", "qwen-strong")
    tied = {r: Estimate(correctness=0.8, latency=900, compute=2) for r in BOTH}
    assert (
        decide(request(), tied, PROFILES["balanced"], 1000, 10)["selected"]
        == "qwen-fast"
    )


@pytest.mark.parametrize(
    "filters, code",
    [
        ({"max_latency_ms": 1100}, "LATENCY_BUDGET_EXCEEDED"),
        ({"max_compute": 1}, "COMPUTE_BUDGET_EXCEEDED"),
        ({"min_correctness": 0.95}, "INSUFFICIENT_CONFIDENCE"),
        ({"max_output_tokens": 16}, "OUTPUT_CAP_EXCEEDED"),
        ({"allowed": frozenset()}, "ROUTE_DISALLOWED"),
        ({"capable": frozenset()}, "CAPABILITY_MISMATCH"),
    ],
)
def test_infeasible_routes(filters, code):
    result = decide(
        request(**filters),
        predictions(),
        PROFILES["balanced"],
        1000,
        10,
        capability_fallback=True,
    )
    assert result["selected"] is None
    assert result["pareto"] == ()
    assert result["reason_codes"] == ["NO_FEASIBLE_ROUTE"]
    assert code in result["candidates"]["qwen-fast"]["reason_codes"]


def test_missing_artifacts_and_explicit_fallback():
    assert decide(request(), {}, PROFILES["balanced"], 1, 1)["status"] == "abstained"
    assert decide(request(), {}, PROFILES["balanced"], 1, 1, capability_fallback=True)[
        "reason_codes"
    ] == ["EXPLICIT_CAPABILITY_FALLBACK"]
    constrained = decide(
        request(max_latency_ms=90),
        {},
        PROFILES["balanced"],
        1,
        1,
        capability_fallback=True,
    )
    assert constrained["status"] == "abstained"
    assert (
        "LATENCY_BUDGET_UNVERIFIABLE"
        in constrained["candidates"]["qwen-fast"]["reason_codes"]
    )


def test_symbolic_eligibility_is_grammar_gated():
    values = {
        "symbolic": Estimate(
            correctness=0.95, latency=1, budget_latency=1, compute=0, output_cap=0
        )
    }
    invalid = Request(
        text="solve",
        available={"symbolic"},
        symbolic={"operation": "solve", "expression": "x**8 = 2"},
    )
    valid = Request(
        text="solve",
        available={"symbolic"},
        symbolic={"operation": "solve", "expression": "x + 1 = 2"},
    )
    weights = Weights(alpha=1, beta=0, gamma=0)
    assert decide(invalid, values, weights, 1, 1)["selected"] is None
    assert decide(valid, values, weights, 1, 1)["selected"] == "symbolic"


def test_grouped_oof_and_calibrator_support():
    frame = pd.DataFrame(
        {
            "split": ["train"] * 40,
            "group": np.repeat(range(10), 4),
            "correct": [0, 1] * 20,
        }
    )
    raw, folds = oof(DummyClassifier(strategy="prior"), frame)
    for ins, outs in folds:
        assert set(frame.iloc[ins].group).isdisjoint(frame.iloc[outs].group)
    assert sorted(np.concatenate([outs for _, outs in folds])) == list(
        range(len(frame))
    )
    assert oof(DummyClassifier(), frame.assign(correct=0)) is None
    assert oof(DummyClassifier(), frame.iloc[:4]) is None
    with pytest.raises(ValueError, match="training groups only"):
        oof(DummyClassifier(), frame.assign(split="validation"))
    assert sigmoid(raw, np.zeros(len(raw), dtype=int)) is None
    mapping = sigmoid(raw, frame.correct)
    probabilities = mapping.predict_proba(logits([0, 0.5, 1]))[:, 1]
    assert np.all((0 <= probabilities) & (probabilities <= 1))


def test_default_features_are_cpu_only(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("Embedding or network was invoked")

    monkeypatch.setattr(phase2b_data, "embeddings", fail)
    monkeypatch.setattr("httpx.Client.send", fail)
    values = phase2c.infer_candidates(
        request(),
        None,
        None,
        None,
        None,
        False,
        {"correctness": "missing", "latency": "missing"},
    )
    assert set(values) == BOTH
    assert features(request(), "qwen-fast")["condition"] == "unknown"


def test_model_and_artifact_integrity():
    with pytest.raises(ValueError):
        phase2b.load_local("correctness", "0" * 64)
    listed = {}
    for line in (ROOT / "SHA256SUMS").read_text().splitlines():
        digest, file = line.split("  ")
        listed[file] = digest
        assert digest == phase2c.sha(ROOT / file)
    with pytest.raises(ValueError, match="checksum"):
        phase2c.load_calibrator(ROOT, "0" * 64)
    assert phase2c.load_calibrator(
        ROOT, listed["sigmoid.joblib"]
    ).classes_.tolist() == [0, 1]
    configuration = json.loads((ROOT / "policy-config.json").read_text())
    latency = phase2c.load_latency(ROOT, configuration, listed["warm-execution.joblib"])
    row = features(request(), "qwen-fast")
    estimates = latency.predict(row)
    method, envelope = latency.selected(row, estimates)
    assert method == "empirical" and envelope >= estimates[method] > 0
    assert set(listed) == {p.name for p in ROOT.iterdir()} - {"SHA256SUMS"}


def test_replay_reproducible_without_held_out_access(tmp_path, monkeypatch):
    original = Path.open

    def guarded(path, *args, **kwargs):
        if path.name == phase2a.HELD_OUT:
            pytest.fail("Held-out task contents were opened")
        return original(path, *args, **kwargs)

    def offline(*args, **kwargs):
        pytest.fail("Phase 2C replay attempted network access")

    monkeypatch.setattr(Path, "open", guarded)
    monkeypatch.setattr("httpx.Client.send", offline)
    with threadpool_limits(limits=1):
        phase2c.run(tmp_path)
    for name in (
        "manifest.json",
        "calibration.json",
        "grouped-oof.csv",
        "policy-config.json",
        "latency.json",
        "policy-predictions.json",
        "policy-comparison.json",
        "decision-examples.json",
        "policy-tradeoffs.svg",
    ):
        assert (ROOT / name).read_bytes() == (tmp_path / name).read_bytes()
    for directory in (ROOT, tmp_path):
        digests = dict(
            reversed(line.split("  "))
            for line in (directory / "SHA256SUMS").read_text().splitlines()
        )
        calibrator = phase2c.load_calibrator(directory, digests["sigmoid.joblib"])
        config = json.loads((directory / "policy-config.json").read_text())
        latency = phase2c.load_latency(
            directory, config, digests["warm-execution.joblib"]
        )
        fitted_outputs = (
            calibrator.predict_proba(logits([0.10, 0.25, 0.5, 0.8])).tolist(),
            [
                latency.predict(features(request(resident_models=state), "qwen-strong"))
                for state in (None, (), ("qwen2.5:1.5b",), ("qwen2.5:7b",))
            ],
        )
        if directory == ROOT:
            expected = fitted_outputs
        else:
            assert fitted_outputs == expected
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["held_out_outcomes"] == 0
    assert set(manifest["training_groups"]).isdisjoint(manifest["validation_groups"])
