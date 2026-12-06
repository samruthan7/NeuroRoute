"""Phase 2B contract and leakage regressions. Generated labels/vectors are test fixtures."""

from hashlib import sha256
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import Pipeline
from threadpoolctl import threadpool_limits

from backend.app.schemas import SymbolicInput
from ml.collect.pilot import write_jsonl
from ml.prepare.phase2a import (
    DEVELOPMENT,
    HELD_OUT,
    MANIFEST,
    RUBRIC,
    SEED,
    SPLITS,
    STRATA,
    VERSION,
    Task,
    assign_groups,
    assignment_rows,
    checksum,
    json_file,
    load_development,
    select_development,
)
from ml.train import phase2b
from ml.train.phase2b_features import (
    EMBEDDING,
    FeatureInput,
    cost_proxy,
    extract,
    symbolic_eligible,
)
from ml.train.phase2b_models import (
    fit_candidates,
    grouped_folds,
    prediction,
    preprocess,
)


def frame(kind: str) -> pd.DataFrame:
    rng = np.random.default_rng(27)
    rows = []
    for i in range(16):
        vector = rng.normal(size=384)
        for j, route in enumerate(("qwen-fast", "qwen-strong")):
            value = FeatureInput.model_validate(
                {
                    "text": f"Return only the number {i} in this synthetic fixture.",
                    "route": route,
                    "embedding": vector,
                    "resident_models": ["qwen2.5:1.5b"] if i % 2 else [],
                }
            )
            rows.append(
                {
                    **extract(value),
                    "group": f"fixture-{i // 2}",
                    "task_id": f"fixture-{i}",
                    "split": "train",
                    "correct": (i + j) % 2,
                    "wall_ms": float(1000 + 700 * j + 20 * i),
                }
            )
    return pd.DataFrame(rows)


def test_feature_schema_rejects_target_fields_and_malformed_embeddings() -> None:
    good = {"text": "Answer 1+2. Cite [d1].", "route": "qwen-fast"}
    for unknown in (
        "expected",
        "answer",
        "correct",
        "category",
        "difficulty",
        "run_wall_ms",
        "output_tokens",
        "group",
        "stop_reason",
    ):
        with pytest.raises(ValidationError, match="Extra inputs"):
            FeatureInput.model_validate({**good, unknown: "unavailable pre-execution"})
    for invalid in ([1.0], [float("nan")] * 384):
        with pytest.raises(ValidationError):
            FeatureInput.model_validate({**good, "embedding": invalid})
    value = FeatureInput.model_validate(good)
    row = extract(value)
    assert row == extract(FeatureInput.model_validate_json(value.model_dump_json()))
    assert row["operators"] == 1 and row["requires_citation"] == 1
    assert row["queue_depth"] is None and row["residency"] == "unknown"
    assert not set(EMBEDDING).intersection(row)
    proxy = cost_proxy(value)
    assert proxy["direct_api_charge"] == 0 and proxy["energy_joules"] is None


@pytest.mark.parametrize(
    ("operation", "expression", "eligible"),
    [
        ("solve", "3*x+5=26", True),
        ("solve", "x=x", False),
        ("solve", "((x+1)**8)**8=1", False),
        ("solve", "x**5=1", False),
        ("arithmetic", "10 / 2 + 3", True),
        ("arithmetic", "x + 1", False),
        ("arithmetic", "1/0", False),
        ("simplify", "sin(x)", False),
        ("integrate", "1/(x+1)", False),
    ],
)
def test_symbolic_grammar(operation: str, expression: str, eligible: bool) -> None:
    assert (
        symbolic_eligible(
            SymbolicInput.model_validate(
                {
                    "operation": operation,
                    "expression": expression,
                }
            )
        )
        is eligible
    )
    assert not symbolic_eligible(None)


@pytest.fixture
def synthetic_development_data(tmp_path: Path) -> Path:
    splits = assign_groups()
    tasks = [
        Task(
            id=f"{group}-{index + 1:02d}",
            group=group,
            stratum=stratum,
            split=splits[group],
            category="arithmetic",
            difficulty="easy",
            prompt=f"Fixture {group}: calculate {index} + 101.",
            expected=str(index + 101),
            scorer="number",
            symbolic=SymbolicInput(operation="arithmetic", expression=f"{index} + 101"),
            provenance={"method": group, "seed": f"{SEED}/{group}/{index}"},
        )
        for stratum, groups in STRATA.items()
        for group in groups
        if splits[group] != "test"
        for index in range(5)
    ]
    write_jsonl(tmp_path / DEVELOPMENT, [t.model_dump(mode="json") for t in tasks])
    write_jsonl(tmp_path / SPLITS, assignment_rows(tasks))
    json_file(
        tmp_path / MANIFEST,
        {
            "dataset": VERSION,
            "rubric": RUBRIC,
            "seed": SEED,
            "development_ids": select_development(tasks),
            "files_sha256": {
                name: checksum(tmp_path / name) for name in (DEVELOPMENT, SPLITS)
            },
        },
    )
    return tmp_path


def test_development_loader_never_reads_held_out_labels(
    synthetic_development_data: Path,
) -> None:
    tmp_path = synthetic_development_data
    assert not (tmp_path / HELD_OUT).exists()
    manifest, tasks = load_development(tmp_path, full=True)
    assert len(manifest) == 64 and len(tasks) == 120
    train = {t.group for t in tasks if t.split == "train"}
    validation = {t.group for t in tasks if t.split == "validation"}
    assert len(train) == 18 and len(validation) == 6 and train.isdisjoint(validation)
    assert len({t.id for t in tasks}) == 120 and {t.split for t in tasks} == {
        "train",
        "validation",
    }
    path = tmp_path / DEVELOPMENT
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Checksum mismatch"):
        load_development(tmp_path, full=True)


def test_grouped_cv_uses_fold_local_pca_and_prevents_overlap() -> None:
    data = frame("correctness")
    for train, score in grouped_folds(data):
        training, validation = data.iloc[train], data.iloc[score]
        assert set(training["group"]).isdisjoint(validation["group"])
        assert set(training["task_id"]).isdisjoint(validation["task_id"])
        pipe = preprocess("correctness", "combined").set_params(
            semantic__n_components=2
        )
        pipe.fit(training)
        pca = pipe.named_transformers_["semantic"]
        np.testing.assert_allclose(
            pca.mean_, training[list(EMBEDDING)].to_numpy().mean(axis=0)
        )
        assert not np.allclose(pca.mean_, data[list(EMBEDDING)].to_numpy().mean(axis=0))
        assert pipe.transform(validation).shape[1] == len(pipe.get_feature_names_out())
    with pytest.raises(ValueError, match="Only training"):
        grouped_folds(data.assign(split="validation"))


@pytest.mark.parametrize("kind", ("correctness", "latency"))
def test_fitted_candidates_reproduce(kind: str) -> None:
    data = frame(kind)
    with threadpool_limits(limits=1):
        first, cv, folds = fit_candidates(data, kind)
        second, repeat_cv, repeat_folds = fit_candidates(data, kind)
    assert cv == repeat_cv and folds == repeat_folds
    for key in first:
        values = prediction(first[key], data, kind)
        assert np.isfinite(values).all() and (values >= 0).all()
        if kind == "correctness":
            assert (values <= 1).all()
        np.testing.assert_allclose(
            values, prediction(second[key], data, kind), rtol=1e-10, atol=1e-8
        )


@pytest.mark.parametrize("kind", ("correctness", "latency"))
def test_local_serialization_and_missing_optional_features(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = frame(kind)
    if kind == "correctness":
        estimator, target = LogisticRegression(solver="liblinear"), "correct"
    else:
        estimator, target = Ridge(), "wall_ms"
    model = Pipeline([("features", preprocess(kind, "lexical")), ("model", estimator)])
    model.fit(data, data[target])

    monkeypatch.chdir(tmp_path)
    phase2b.ARTIFACTS.mkdir(parents=True)
    path = phase2b.ARTIFACTS / f"{kind}.joblib"
    joblib.dump(model, path)
    digest = sha256(path.read_bytes()).hexdigest()
    loaded = phase2b.load_local(kind, digest)
    value = FeatureInput(text="Answer 5+4.", route="qwen-strong")
    assert phase2b.infer(model, value, kind) == phase2b.infer(loaded, value, kind)
    with pytest.raises(ValueError, match="checksum"):
        phase2b.load_local(kind, "a" * 64)
    if kind == "correctness":
        semantic = Pipeline(
            [
                (
                    "features",
                    preprocess(kind, "semantic").set_params(semantic__n_components=2),
                ),
                ("model", LogisticRegression(solver="liblinear")),
            ]
        ).fit(data, data[target])
        with pytest.raises(ValueError, match="MiniLM"):
            phase2b.infer(semantic, value, kind)


def test_task_block_importance_retains_route_as_a_predictor() -> None:
    data = frame("correctness")
    pipeline = Pipeline(
        [
            ("features", preprocess("correctness", "lexical")),
            ("model", LogisticRegression(solver="liblinear")),
        ]
    ).fit(data, data["correct"])
    result = phase2b.importance(pipeline, "lexical/logistic", data, "correctness")
    assert result["paired_tasks"] == 16
    assert set(result["permutation_loss_increase"]) == {"lexical", "route"}
