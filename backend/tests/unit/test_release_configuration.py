import pytest

from backend.app.auth import quota
from backend.app.config import load_runtime


def test_production_environment_requires_verified_runtime_tls(monkeypatch):
    monkeypatch.setenv("NEUROROUTE_MODE", "production")
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValueError):
        load_runtime()
    prefix = "postgresql://neuroroute_app:fixture@db.invalid:5432/postgres?sslmode="
    monkeypatch.setenv("DATABASE_URL", prefix + "require")
    with pytest.raises(ValueError, match="hostname-verifying"):
        load_runtime()
    monkeypatch.setenv("DATABASE_URL", prefix + "verify-full")
    assert load_runtime().neuroroute_mode == "production"
    monkeypatch.setenv("MIGRATION_DATABASE_URL", "fixture")
    with pytest.raises(ValueError, match="Invalid production"):
        load_runtime()


def test_container_requires_the_fixed_external_provider_origin(monkeypatch):
    monkeypatch.setenv("NEUROROUTE_MODE", "container")
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://neuroroute_app:fixture@db.invalid/db?sslmode=verify-full",
    )
    for origin in ("http://127.0.0.1:11434", "http://host.docker.internal:11434/extra"):
        monkeypatch.setenv("OLLAMA_BASE_URL", origin)
        with pytest.raises(ValueError):
            load_runtime()
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434")
    assert load_runtime().ollama_base_url == "http://host.docker.internal:11434"


def test_write_quota_has_owner_and_global_bounds_and_resets(monkeypatch):
    from uuid import uuid4

    owner, other, third = uuid4(), uuid4(), uuid4()
    now = 2.5
    monkeypatch.setattr(quota, "monotonic", lambda: now)
    limiter = quota.WriteLimit()
    for _ in range(12):
        assert limiter.retry_after(owner) is None
    assert limiter.retry_after(owner) == 58
    for _ in range(12):
        assert limiter.retry_after(other) is None
    assert limiter.retry_after(third) == 58
    now = 60
    assert limiter.retry_after(third) is None


def test_dockerfile_copies_all_runtime_ml_and_benchmark_modules():
    import ast
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    visited: set[Path] = set()
    queue = list((root / "backend" / "app").rglob("*.py"))
    needed: set[str] = set()

    while queue:
        path = queue.pop()
        if path in visited or not path.exists():
            continue
        visited.add(path)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            mods: list[str] = []
            if isinstance(node, ast.Import):
                mods = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module]
                mods.extend(f"{node.module}.{alias.name}" for alias in node.names)
            for mod in mods:
                if mod.startswith(("ml.", "benchmarks.", "backend.")):
                    rel_py = Path(*mod.split(".")).with_suffix(".py")
                    rel_pkg = Path(*mod.split(".")) / "__init__.py"
                    for cand in (rel_py, rel_pkg):
                        full = root / cand
                        if full.exists():
                            needed.add(cand.as_posix())
                            queue.append(full)

    dockerfile = (root / "backend" / "Dockerfile").read_text(encoding="utf-8")
    final_stage = dockerfile.split("FROM python:3.12.14-slim")[-1]
    copied_sources: set[str] = set()
    for line in final_stage.splitlines():
        stripped = line.strip()
        if stripped.startswith("COPY ") and "--from=" not in stripped:
            parts = stripped.split()[1:-1]
            copied_sources.update(parts)

    missing = sorted(
        mod
        for mod in needed
        if not mod.startswith("backend/") and mod not in copied_sources
    )
    assert missing == [], f"Missing runtime modules in backend/Dockerfile: {missing}"
    assert "ca-certificates" in final_stage
    assert "backend.app.main" in final_stage
    assert "backend.app.agent" in final_stage


def test_container_cloud_only_profile_succeeds_without_ollama_or_optional_keys(
    monkeypatch,
):
    from backend.app.main import _safe_config_diagnostics, create_app

    monkeypatch.setenv("NEUROROUTE_MODE", "container")
    monkeypatch.setenv("NEUROROUTE_CLOUD_MODE", "cloud_only")
    monkeypatch.setenv("NEUROROUTE_ENABLE_NLI", "false")
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://neuroroute_app.proj123:fixture@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=verify-full",
    )
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "cf-acct-fixture")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf-token-fixture")
    monkeypatch.setenv("TAVILY_API_KEY", "")
    monkeypatch.setenv("GUEST_PROVISION_SECRET", "")

    cfg = load_runtime()
    assert cfg.neuroroute_mode == "container"
    assert cfg.neuroroute_cloud_mode == "cloud_only"
    assert cfg.neuroroute_enable_nli is False
    assert cfg.tavily_api_key is None
    assert cfg.guest_provision_secret is None
    from fastapi.testclient import TestClient

    with TestClient(create_app(cfg)) as client:
        assert client.get("/healthz").status_code == 200

    monkeypatch.setenv(
        "DATABASE_URL", "postgresql://bad_user:fakeonly123@db.invalid/db"
    )
    with pytest.raises(ValueError) as exc_info:
        load_runtime()
    diag = _safe_config_diagnostics(exc_info.value)
    assert "database_url" in diag
    assert "fakeonly123" not in diag
