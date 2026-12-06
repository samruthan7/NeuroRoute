import os
import re
from typing import Literal
from urllib.parse import parse_qs, urlsplit, urlunsplit
from uuid import UUID

from pydantic import Field, SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class LocalSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_fast_model: Literal["qwen2.5:1.5b"] = "qwen2.5:1.5b"
    ollama_strong_model: Literal["qwen2.5:7b"] = "qwen2.5:7b"
    ollama_embedding_model: Literal["all-minilm:l6-v2"] = "all-minilm:l6-v2"
    ollama_num_ctx: int = Field(2048, ge=1024, le=4096)
    ollama_num_predict: int = Field(256, ge=1, le=256)
    ollama_temperature: float = Field(0, ge=0, le=1)
    ollama_seed: int = Field(42, ge=0, le=2**31 - 1)
    ollama_concurrency: int = Field(1, ge=1, le=1)
    neuroroute_cloud_mode: Literal["auto", "cloud_only", "local_only", "hybrid"] = (
        "auto"
    )
    neuroroute_enable_nli: bool = True
    neuroroute_max_concurrent_executions: int = Field(4, ge=1, le=32)
    neuroroute_per_guest_daily_requests: int = Field(40, ge=1, le=1000)
    neuroroute_global_daily_neurons: int = Field(9000, ge=100, le=1_000_000)
    cloudflare_account_id: str | None = None
    cloudflare_api_token: SecretStr | None = None
    cloudflare_fast_model: str = "@cf/meta/llama-3.1-8b-instruct-fast"
    cloudflare_strong_model: str = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    cloudflare_vision_model: str = "@cf/meta/llama-3.2-11b-vision-instruct"
    cloudflare_audio_model: str = "@cf/openai/whisper"
    cloudflare_embedding_model: str = "@cf/baai/bge-small-en-v1.5"
    gemini_api_key: SecretStr | None = None
    gemini_fast_model: str = "gemini-2.5-flash-lite"
    gemini_strong_model: str = "gemini-2.5-flash"
    gemini_vision_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "text-embedding-004"
    groq_api_key: SecretStr | None = None
    groq_fast_model: str = "llama-3.1-8b-instant"
    groq_strong_model: str = "llama-3.3-70b-versatile"
    groq_vision_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    groq_audio_model: str = "whisper-large-v3-turbo"
    openrouter_api_key: SecretStr | None = None
    openrouter_fast_model: str = "qwen/qwen-2.5-7b-instruct"
    openrouter_strong_model: str = "qwen/qwen-2.5-72b-instruct"
    openrouter_vision_model: str = "qwen/qwen2.5-vl-72b-instruct"
    openai_compat_base_url: str | None = None
    openai_compat_api_key: SecretStr | None = None
    openai_compat_provider_name: str = "openai-compat"
    openai_compat_fast_model: str | None = None
    openai_compat_strong_model: str | None = None
    openai_compat_vision_model: str | None = None
    openai_compat_audio_model: str | None = None
    openai_compat_embedding_model: str | None = None
    tavily_api_key: SecretStr | None = None
    guest_provision_secret: SecretStr | None = None
    guest_session_ttl_hours: int = Field(24, ge=1, le=168)

    @field_validator(
        "cloudflare_account_id",
        "cloudflare_api_token",
        "gemini_api_key",
        "groq_api_key",
        "openrouter_api_key",
        "openai_compat_api_key",
        "openai_compat_fast_model",
        "openai_compat_strong_model",
        "openai_compat_vision_model",
        "openai_compat_audio_model",
        "openai_compat_embedding_model",
        "tavily_api_key",
        "guest_provision_secret",
        mode="before",
    )
    @classmethod
    def empty_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("openai_compat_base_url")
    @classmethod
    def validate_openai_compat_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        url = urlsplit(value.strip())
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError("expected an HTTPS OpenAI-compatible base URL")
        return value.strip().rstrip("/")

    @field_validator("ollama_base_url")
    @classmethod
    def local_only(cls, value: str, info: ValidationInfo) -> str:
        url = urlsplit(value)
        hosts = {"127.0.0.1", "localhost", "::1"}
        cloud_only = (
            info.data.get("neuroroute_cloud_mode") == "cloud_only"
            or os.environ.get("NEUROROUTE_CLOUD_MODE") == "cloud_only"
        )
        if os.environ.get("NEUROROUTE_MODE") == "container" and cls is Settings:
            hosts = (
                {"127.0.0.1", "localhost", "::1", "host.docker.internal"}
                if cloud_only
                else {"host.docker.internal"}
            )
        if (
            url.scheme != "http"
            or url.hostname not in hosts
            or url.username
            or url.password
            or url.path not in {"", "/"}
            or url.query
            or url.fragment
            or not url.port
        ):
            raise ValueError(
                "expected a private Ollama HTTP origin with an explicit port"
            )
        return value.rstrip("/")


def validate_db_url(value: SecretStr, *, runtime: bool) -> SecretStr:
    cleaned = value.get_secret_value().strip()
    url = urlsplit(cleaned)
    modes = parse_qs(url.query).get("sslmode", [])
    role, _, project = (url.username or "").partition(".")
    runtime_login = role == "neuroroute_app"
    qualified_session_login = (
        runtime_login
        and re.fullmatch(r"[a-z0-9]+", project) is not None
        and bool(url.hostname and url.hostname.endswith(".pooler.supabase.com"))
        and url.port == 5432
    )
    if (
        url.scheme != "postgresql"
        or not url.hostname
        or not url.username
        or not url.password
        or modes not in [["require"], ["verify-ca"], ["verify-full"]]
        or (
            not (url.username == "neuroroute_app" or qualified_session_login)
            if runtime
            else runtime_login
        )
    ):
        raise ValueError("expected a TLS PostgreSQL URL for the designated identity")
    return value


class Settings(LocalSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.runtime"),
        extra="ignore",
        hide_input_in_errors=True,
    )
    neuroroute_mode: Literal["development", "demo", "production", "container"] = (
        "development"
    )
    routing_experimental_owners: frozenset[UUID] = frozenset()
    database_url: SecretStr

    @field_validator("database_url")
    @classmethod
    def validate_runtime(cls, value: SecretStr) -> SecretStr:
        return validate_db_url(value, runtime=True)


class MigrationSettings(BaseSettings):
    model_config = LocalSettings.model_config
    migration_database_url: SecretStr

    @field_validator("migration_database_url")
    @classmethod
    def validate_migration(cls, value: SecretStr) -> SecretStr:
        raw = urlsplit(value.get_secret_value())
        if "sslmode" not in parse_qs(raw.query, keep_blank_values=True):
            query = "&".join(part for part in (raw.query, "sslmode=require") if part)
            value = SecretStr(urlunsplit(raw._replace(query=query)))
        return validate_db_url(value, runtime=False)


def load_runtime() -> Settings:
    mode = os.environ.get("NEUROROUTE_MODE", "development")
    if mode == "development":
        config = Settings()  # type: ignore[call-arg]
        if config.neuroroute_mode != mode:
            raise ValueError("Select the runtime mode in the process environment")
        return config
    if (
        mode not in {"demo", "production", "container"}
        or "MIGRATION_DATABASE_URL" in os.environ
    ):
        raise ValueError("Invalid production environment")
    if mode == "demo":
        return Settings(_env_file=".env.runtime")  # type: ignore[call-arg]
    config = Settings(_env_file=None)  # type: ignore[call-arg]
    query = parse_qs(urlsplit(config.database_url.get_secret_value()).query)
    if query.get("sslmode") != ["verify-full"]:
        raise ValueError("Production requires hostname-verifying database TLS")
    return config
