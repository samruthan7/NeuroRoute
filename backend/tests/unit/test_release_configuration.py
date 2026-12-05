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
