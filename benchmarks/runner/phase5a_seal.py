"""Write the pre-inference protocol and task order from metadata alone."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import httpx

from backend.app.adapters.ollama import PROMPT_VERSION
from backend.app.config import LocalSettings, Settings
from backend.app.execution.nli import CHECKSUMS as NLI_CHECKSUMS
from backend.app.execution.nli import MODEL_DIR as NLI_DIRECTORY
from benchmarks.runner.phase5a_audit import audit
from benchmarks.runner.phase5a_freeze import CHECKSUM_NAME, FROZEN_NAME, primary_order
from benchmarks.runner.phase5a_residency import SEQUENCES
from ml.prepare.phase2a import DATA, MANIFEST, SPLITS, read_rows

CRITICAL = {
    "provider_models",
    "symbolic",
    "retrieval",
    "nli",
    "restricted_database",
    "pooler_owner_scope",
    "policy_compile",
    "reserves",
    "relay_telemetry",
    "scoring_replay",
    "authorization_restoration",
    "fixed_strong_pipeline",
    "training_provenance",
    "residency_configuration",
}
SOURCES = (
    "docs/BENCHMARK_PROTOCOL.md",
    "backend/app/adapters/ollama.py",
    "backend/app/schemas.py",
    "backend/app/execution/dag.py",
    "backend/app/execution/graph_executor.py",
    "backend/app/execution/graph_compiler.py",
    "backend/app/execution/verification.py",
    "backend/app/routing/service.py",
    "backend/app/api/graphs.py",
    "benchmarks/runner/phase5a.py",
    "benchmarks/runner/phase5a_checkpoint.py",
    "benchmarks/runner/phase5a_freeze.py",
    "benchmarks/runner/phase5a_live.py",
    "benchmarks/runner/phase5a_preflight.py",
    "benchmarks/runner/phase5a_project.py",
    "benchmarks/runner/phase5a_resources.py",
    "benchmarks/runner/phase5a_residency.py",
    "benchmarks/runner/phase5a_seal.py",
    "benchmarks/runner/phase5a_stage.py",
    "ml/evaluate/phase5a_metrics.py",
    "ml/evaluate/phase5a_report.py",
    "ml/evaluate/phase5a_score.py",
    "ml/evaluate/phase5a_statistics.py",
    "ml/evaluate/phase4_paired.py",
    "ml/prepare/phase2a.py",
    "uv.lock",
)


def canonical(value) -> bytes:
    return (
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode()


def provider_identity(settings: LocalSettings) -> tuple[dict, str]:
    with httpx.Client(
        base_url=settings.ollama_base_url, trust_env=False, timeout=5
    ) as provider:
        tags = provider.get("/api/tags").raise_for_status().json()["models"]
        version = provider.get("/api/version").raise_for_status().json()["version"]
    wanted = {
        settings.ollama_fast_model,
        settings.ollama_strong_model,
        settings.ollama_embedding_model,
    }
    digests = {row["name"]: row["digest"] for row in tags if row["name"] in wanted}
    if digests.keys() != wanted:
        raise ValueError("A required provider model is unavailable")
    return digests, version


def seal(directory: Path, preflight: Path) -> str:
    audit()
    evidence = json.loads(preflight.read_bytes())
    missing = sorted(key for key in CRITICAL if evidence.get(key) is not True)
    if missing:
        raise ValueError(
            f"Critical feasibility evidence is incomplete: {', '.join(missing)}"
        )
    test_ids = sorted(
        row["id"] for row in read_rows(DATA / SPLITS) if row["split"] == "test"
    )
    settings = Settings()
    digests, version = provider_identity(settings)
    measured_provider = evidence.get("provider_identity")
    if measured_provider != {"models": digests, "version": version}:
        raise ValueError("The model identity differs from the development preflight")
    sources = (
        *SOURCES,
        str(preflight),
        str(DATA / MANIFEST),
        str(DATA / SPLITS),
        "artifacts/phase2b/models-v1/SHA256SUMS",
        "artifacts/phase2c/v1/manifest.json",
        *(str(NLI_DIRECTORY / name) for name in NLI_CHECKSUMS),
    )
    protocol = {
        "version": "phase5a-protocol-v1",
        "sealed_at": datetime.now(UTC).isoformat(),
        "critical_preflight_passed": True,
        "primary_comparison": ["D", "B"],
        "primary_policies": list("ABCDE"),
        "additional_policies": {
            "F": "all tasks",
            "G": "evidence and language tasks whose initial graph is matched",
            "H": "evidence_grounded",
            "I": "typed symbolic input",
            "J": "unassisted and evidence generation",
        },
        "order": primary_order(test_ids),
        "test_ids": test_ids,
        "scorer": "phase2a-rubric-v1",
        "prompt_version": PROMPT_VERSION,
        "model_digests": digests,
        "ollama_version": version,
        "settings": settings.model_dump(
            include=set(LocalSettings.model_fields) - {"ollama_base_url"}
        ),
        "retry": {"post_same_idempotency_key_total": 3, "get_attempts_per_read": 3},
        "budgets": {
            "initial_tokens": 256,
            "aggregate_tokens": 304,
            "deadline_seconds": 120,
            "retrieval_reserve": 32,
            "larger_model_reserve": 48,
            "graph_attempts": 12,
            "verification_attempts": 2,
            "revisions": 1,
        },
        "sampling": {"interval_seconds": 5, "scope": "Windows host and GPU 0"},
        "residency_sequences": SEQUENCES,
        "statistics": {"group_bootstrap_seed": 20261201, "replicates": 10000},
        "source_sha256": {
            name: sha256(Path(name).read_bytes()).hexdigest() for name in sources
        },
    }
    raw = canonical(protocol)
    digest = sha256(raw).hexdigest()
    directory.mkdir(parents=True, exist_ok=False)
    (directory / FROZEN_NAME).write_bytes(raw)
    (directory / CHECKSUM_NAME).write_text(digest + "\n", encoding="ascii")
    return digest
