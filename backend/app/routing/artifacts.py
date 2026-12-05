"""Trusted manifest for the reviewed Phase 2C deployment artifact set."""

import hashlib
import io
import json
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Any

ARTIFACTS = Path(__file__).resolve().parents[3] / "artifacts"
CONFIG = "2a7db7c1d8cd64e87c3febaecb2940473afd69c3ad5b547116dce79cfa993151"
MODELS = {
    "correctness": "81da35e433c4a60b23fc563dabb279cbb342e4f0751934b185fd0fbf26be29bd",
    "latency": "790f2ec6a3fb17efc6ecec7c36e9f4a9e2a517e507f46cee04b6e98b5a32f362",
    "warm-execution": "6493b8411fd8e1566e8d52a4a73b26b6b0d5d7751df3d50d798f0ed4176f842e",
}


def checked_bytes(path: Path, expected: str) -> bytes:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("artifact_checksum_mismatch")
    return data


def load(root: Path = ARTIFACTS) -> tuple[dict[str, Any], Any, Any]:
    import joblib
    from sklearn.pipeline import Pipeline

    from ml.evaluate.phase2c_estimators import Latency
    from ml.train.phase2b_features import SCHEMA

    if sys.version_info[:2] != (3, 12) or version("scikit-learn") != "1.6.1":
        raise ValueError("artifact_dependency_mismatch")
    phase2c = root / "phase2c" / "v1"
    phase2b = root / "phase2b" / "models-v1"
    config = json.loads(checked_bytes(phase2c / "policy-config.json", CONFIG))
    if config["version"] != "phase2c-v1" or config["selected_probability"] != "raw":
        raise ValueError("artifact_policy_mismatch")
    manifest = json.loads(
        checked_bytes(
            phase2c / "manifest.json",
            "35912bd1271675623ac7bdb3b94a6a64ce9ff3508196141404430ea97db221bd",
        )
    )
    if manifest["version"] != config["version"] or manifest["held_out_outcomes"] != 0:
        raise ValueError("artifact_provenance_mismatch")
    schema = json.loads(
        checked_bytes(
            phase2b / "feature-schema.json",
            "230dc8d5808e3257e886917f3b100dd343bf39a4428c39a44f71daf29be9ffdf",
        )
    )
    if schema["version"] != SCHEMA:
        raise ValueError("artifact_feature_schema_mismatch")
    training = json.loads(
        checked_bytes(
            phase2b / "training-manifest.json",
            "0fcc32f1a3f05eb75dbd359d0b4251a180b1f10063a886563ea62e395765b7e8",
        )
    )
    if (
        training["artifact_version"] != "phase2b-models-v1"
        or training["dataset_manifest_sha256"]
        != manifest["development_manifest_sha256"]
    ):
        raise ValueError("artifact_provenance_mismatch")
    for dependency in ("joblib", "numpy", "pandas", "scipy", "threadpoolctl"):
        if version(dependency) != training["dependencies"][dependency]:
            raise ValueError("artifact_dependency_mismatch")
    config["training_configurations"] = training["configurations"]
    pipelines = {}
    for name, expected in MODELS.items():
        directory = phase2c if name == "warm-execution" else phase2b
        if name != "warm-execution" and config["source_models"][name] != expected:
            raise ValueError("artifact_model_mismatch")
        pipeline = joblib.load(
            io.BytesIO(checked_bytes(directory / f"{name}.joblib", expected))
        )
        if not isinstance(pipeline, Pipeline) or list(pipeline.named_steps) != [
            "features",
            "model",
        ]:
            raise ValueError("artifact_pipeline_mismatch")
        pipelines[name] = pipeline
    latency = Latency(
        pipelines["latency"],
        pipelines["warm-execution"],
        config["latency_training_cells"],
        config["latency_overrides"],
    )
    return config, pipelines["correctness"], latency
