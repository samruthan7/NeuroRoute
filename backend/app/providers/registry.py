"""Unified provider & capability registry for local and hosted inference."""

from time import monotonic

import httpx

from backend.app.adapters.ollama import Ollama
from backend.app.config import Settings
from backend.app.providers.cloudflare import CloudflareWorkersAIProvider
from backend.app.providers.contracts import (
    Modality,
    ModelProvider,
    ModelTier,
    ProviderError,
    RegisteredModel,
    TaskCategory,
)
from backend.app.providers.gemini import GeminiProvider
from backend.app.providers.health import ProviderHealthTracker
from backend.app.providers.ollama_provider import OllamaProvider
from backend.app.providers.openai_compat import OpenAICompatibleProvider

ALL_TEXT_TASKS: tuple[TaskCategory, ...] = (
    "general_qa",
    "math_symbolic",
    "coding",
    "document_qa",
    "data_analysis",
    "multi_step_reasoning",
    "structured_output",
)


class ModelProviderRegistry:
    def __init__(
        self,
        settings: Settings,
        ollama: Ollama | None,
        http_client: httpx.AsyncClient,
        health: ProviderHealthTracker | None = None,
    ) -> None:
        self.settings = settings
        self.http_client = http_client
        self.health = health or ProviderHealthTracker()
        self.providers: dict[str, ModelProvider] = {}
        self.models: dict[str, RegisteredModel] = {}
        self._ollama = ollama
        self._ollama_live_models: set[str] | None = None
        self._ollama_checked_at: float = 0.0
        self._build()

    def _build(self) -> None:
        mode = self.settings.neuroroute_cloud_mode
        allow_cloud = mode in {"auto", "cloud_only", "hybrid"}
        allow_local = mode in {"auto", "local_only", "hybrid"}

        if (
            allow_cloud
            and self.settings.cloudflare_account_id
            and self.settings.cloudflare_api_token
        ):
            self.providers["cloudflare"] = CloudflareWorkersAIProvider(
                account_id=self.settings.cloudflare_account_id,
                api_token=self.settings.cloudflare_api_token.get_secret_value(),
                client=self.http_client,
            )
            self._register(
                RegisteredModel(
                    id="cloud-fast-cf",
                    model_name=self.settings.cloudflare_fast_model,
                    provider="cloudflare",
                    tier="tier1_fast",
                    modalities=("text",),
                    task_categories=ALL_TEXT_TASKS,
                    context_limit=128_000,
                    max_output_tokens=2048,
                    estimated_latency_ms=850.0,
                    calibrated_routing_supported=False,
                    limitations=(
                        "Cloudflare Workers AI Free tier: 10,000 Neurons/day.",
                    ),
                )
            )
            self._register(
                RegisteredModel(
                    id="cloud-strong-cf",
                    model_name=self.settings.cloudflare_strong_model,
                    provider="cloudflare",
                    tier="tier2_strong",
                    modalities=("text",),
                    task_categories=ALL_TEXT_TASKS,
                    context_limit=32_768,
                    max_output_tokens=2048,
                    estimated_latency_ms=1700.0,
                    calibrated_routing_supported=False,
                    limitations=(
                        "Cloudflare Workers AI Free tier: 10,000 Neurons/day.",
                    ),
                )
            )
            self._register(
                RegisteredModel(
                    id="cloud-vision-cf",
                    model_name=self.settings.cloudflare_vision_model,
                    provider="cloudflare",
                    tier="tier3_specialized",
                    modalities=("text", "vision"),
                    task_categories=("vision", "general_qa"),
                    context_limit=128_000,
                    max_output_tokens=1024,
                    estimated_latency_ms=1800.0,
                    calibrated_routing_supported=False,
                    limitations=("Requires one-time Meta license agreement.",),
                )
            )
            self._register(
                RegisteredModel(
                    id="cloud-audio-cf",
                    model_name=self.settings.cloudflare_audio_model,
                    provider="cloudflare",
                    tier="tier3_specialized",
                    modalities=("audio",),
                    task_categories=("audio",),
                    context_limit=0,
                    max_output_tokens=0,
                    estimated_latency_ms=1200.0,
                    supports_streaming=False,
                    supports_structured_output=False,
                    supports_verification=False,
                    calibrated_routing_supported=False,
                )
            )
            self._register(
                RegisteredModel(
                    id="cloud-embed-cf",
                    model_name=self.settings.cloudflare_embedding_model,
                    provider="cloudflare",
                    tier="tier3_specialized",
                    modalities=("embedding",),
                    task_categories=("document_qa",),
                    context_limit=512,
                    max_output_tokens=1,
                    estimated_latency_ms=300.0,
                    supports_streaming=False,
                    supports_structured_output=False,
                    supports_verification=False,
                    calibrated_routing_supported=False,
                )
            )

        if allow_cloud and self.settings.gemini_api_key:
            key = self.settings.gemini_api_key.get_secret_value()
            self.providers["gemini"] = GeminiProvider(key, self.http_client)
            self._register(
                RegisteredModel(
                    id="cloud-fast-gemini",
                    model_name=self.settings.gemini_fast_model,
                    provider="gemini",
                    tier="tier1_fast",
                    modalities=("text", "vision", "audio"),
                    task_categories=(*ALL_TEXT_TASKS, "vision", "audio"),
                    context_limit=1_000_000,
                    max_output_tokens=2048,
                    estimated_latency_ms=950.0,
                    supports_streaming=True,
                    supports_structured_output=True,
                    supports_verification=True,
                    calibrated_routing_supported=False,
                    limitations=("Hosted API; model loading duration is not exposed.",),
                )
            )
            self._register(
                RegisteredModel(
                    id="cloud-strong-gemini",
                    model_name=self.settings.gemini_strong_model,
                    provider="gemini",
                    tier="tier2_strong",
                    modalities=("text", "vision", "audio"),
                    task_categories=(*ALL_TEXT_TASKS, "vision", "audio"),
                    context_limit=1_000_000,
                    max_output_tokens=4096,
                    estimated_latency_ms=1900.0,
                    supports_streaming=True,
                    supports_structured_output=True,
                    supports_verification=True,
                    calibrated_routing_supported=False,
                    limitations=("Hosted API; model loading duration is not exposed.",),
                )
            )
            self._register(
                RegisteredModel(
                    id="cloud-embed-gemini",
                    model_name=self.settings.gemini_embedding_model,
                    provider="gemini",
                    tier="tier3_specialized",
                    modalities=("embedding",),
                    task_categories=("document_qa",),
                    context_limit=2048,
                    max_output_tokens=1,
                    estimated_latency_ms=350.0,
                    supports_streaming=False,
                    supports_structured_output=False,
                    supports_verification=False,
                    calibrated_routing_supported=False,
                    limitations=(
                        "384-dim truncated Matryoshka projection for pgvector.",
                    ),
                )
            )

        if allow_cloud and self.settings.groq_api_key:
            key = self.settings.groq_api_key.get_secret_value()
            self.providers["groq"] = OpenAICompatibleProvider(
                name="groq",
                base_url="https://api.groq.com/openai/v1",
                api_key=key,
                client=self.http_client,
            )
            self._register(
                RegisteredModel(
                    id="cloud-fast-groq",
                    model_name=self.settings.groq_fast_model,
                    provider="groq",
                    tier="tier1_fast",
                    modalities=("text",),
                    task_categories=ALL_TEXT_TASKS,
                    context_limit=131_072,
                    max_output_tokens=2048,
                    estimated_latency_ms=550.0,
                    calibrated_routing_supported=False,
                    limitations=(
                        "Hosted Groq LPU; rate-limited free/tier quotas apply.",
                    ),
                )
            )
            self._register(
                RegisteredModel(
                    id="cloud-strong-groq",
                    model_name=self.settings.groq_strong_model,
                    provider="groq",
                    tier="tier2_strong",
                    modalities=("text",),
                    task_categories=ALL_TEXT_TASKS,
                    context_limit=131_072,
                    max_output_tokens=4096,
                    estimated_latency_ms=1100.0,
                    calibrated_routing_supported=False,
                    limitations=(
                        "Hosted Groq LPU; rate-limited free/tier quotas apply.",
                    ),
                )
            )
            self._register(
                RegisteredModel(
                    id="cloud-vision-groq",
                    model_name=self.settings.groq_vision_model,
                    provider="groq",
                    tier="tier3_specialized",
                    modalities=("text", "vision"),
                    task_categories=("vision", "general_qa"),
                    context_limit=131_072,
                    max_output_tokens=2048,
                    estimated_latency_ms=1300.0,
                    calibrated_routing_supported=False,
                )
            )
            self._register(
                RegisteredModel(
                    id="cloud-audio-groq",
                    model_name=self.settings.groq_audio_model,
                    provider="groq",
                    tier="tier3_specialized",
                    modalities=("audio",),
                    task_categories=("audio",),
                    context_limit=0,
                    max_output_tokens=0,
                    estimated_latency_ms=900.0,
                    supports_streaming=False,
                    supports_structured_output=False,
                    supports_verification=False,
                    calibrated_routing_supported=False,
                )
            )

        if allow_cloud and self.settings.openrouter_api_key:
            key = self.settings.openrouter_api_key.get_secret_value()
            self.providers["openrouter"] = OpenAICompatibleProvider(
                name="openrouter",
                base_url="https://openrouter.ai/api/v1",
                api_key=key,
                client=self.http_client,
                extra_headers={"X-Title": "NeuroRoute"},
            )
            self._register(
                RegisteredModel(
                    id="cloud-fast-openrouter",
                    model_name=self.settings.openrouter_fast_model,
                    provider="openrouter",
                    tier="tier1_fast",
                    modalities=("text",),
                    task_categories=ALL_TEXT_TASKS,
                    context_limit=32_768,
                    max_output_tokens=2048,
                    estimated_latency_ms=1200.0,
                    calibrated_routing_supported=False,
                )
            )
            self._register(
                RegisteredModel(
                    id="cloud-strong-openrouter",
                    model_name=self.settings.openrouter_strong_model,
                    provider="openrouter",
                    tier="tier2_strong",
                    modalities=("text",),
                    task_categories=ALL_TEXT_TASKS,
                    context_limit=32_768,
                    max_output_tokens=4096,
                    estimated_latency_ms=2200.0,
                    calibrated_routing_supported=False,
                )
            )
            self._register(
                RegisteredModel(
                    id="cloud-vision-openrouter",
                    model_name=self.settings.openrouter_vision_model,
                    provider="openrouter",
                    tier="tier3_specialized",
                    modalities=("text", "vision"),
                    task_categories=("vision", "general_qa"),
                    context_limit=32_768,
                    max_output_tokens=2048,
                    estimated_latency_ms=2400.0,
                    calibrated_routing_supported=False,
                )
            )

        if (
            allow_cloud
            and self.settings.openai_compat_base_url
            and self.settings.openai_compat_api_key
        ):
            pname = self.settings.openai_compat_provider_name
            self.providers[pname] = OpenAICompatibleProvider(
                name=pname,
                base_url=self.settings.openai_compat_base_url,
                api_key=self.settings.openai_compat_api_key.get_secret_value(),
                client=self.http_client,
            )
            for suffix, model_name, tier, mods, tasks in (
                (
                    "fast",
                    self.settings.openai_compat_fast_model,
                    "tier1_fast",
                    ("text",),
                    ALL_TEXT_TASKS,
                ),
                (
                    "strong",
                    self.settings.openai_compat_strong_model,
                    "tier2_strong",
                    ("text",),
                    ALL_TEXT_TASKS,
                ),
                (
                    "vision",
                    self.settings.openai_compat_vision_model,
                    "tier3_specialized",
                    ("text", "vision"),
                    ("vision", "general_qa"),
                ),
                (
                    "audio",
                    self.settings.openai_compat_audio_model,
                    "tier3_specialized",
                    ("audio",),
                    ("audio",),
                ),
                (
                    "embed",
                    self.settings.openai_compat_embedding_model,
                    "tier3_specialized",
                    ("embedding",),
                    ("document_qa",),
                ),
            ):
                if model_name:
                    self._register(
                        RegisteredModel(
                            id=f"cloud-{suffix}-{pname}",
                            model_name=model_name,
                            provider=pname,
                            tier=tier,
                            modalities=mods,
                            task_categories=tasks,
                            context_limit=32_768,
                            max_output_tokens=2048,
                            estimated_latency_ms=1400.0,
                            calibrated_routing_supported=False,
                        )
                    )

        if allow_local and self._ollama is not None:
            self.providers["ollama"] = OllamaProvider(self._ollama)
            self._register(
                RegisteredModel(
                    id="qwen-fast",
                    model_name=self.settings.ollama_fast_model,
                    provider="ollama",
                    tier="tier1_fast",
                    modalities=("text",),
                    task_categories=ALL_TEXT_TASKS,
                    context_limit=self.settings.ollama_num_ctx,
                    max_output_tokens=self.settings.ollama_num_predict,
                    estimated_latency_ms=2200.0,
                    calibrated_routing_supported=True,
                    limitations=("Local Ollama GPU serialized concurrency=1.",),
                )
            )
            self._register(
                RegisteredModel(
                    id="qwen-strong",
                    model_name=self.settings.ollama_strong_model,
                    provider="ollama",
                    tier="tier2_strong",
                    modalities=("text",),
                    task_categories=ALL_TEXT_TASKS,
                    context_limit=self.settings.ollama_num_ctx,
                    max_output_tokens=self.settings.ollama_num_predict,
                    estimated_latency_ms=6100.0,
                    calibrated_routing_supported=True,
                    limitations=("Local Ollama GPU serialized concurrency=1.",),
                )
            )
            self._register(
                RegisteredModel(
                    id="minilm",
                    model_name=self.settings.ollama_embedding_model,
                    provider="ollama",
                    tier="tier3_specialized",
                    modalities=("embedding",),
                    task_categories=("document_qa",),
                    context_limit=512,
                    max_output_tokens=1,
                    estimated_latency_ms=250.0,
                    supports_streaming=False,
                    supports_structured_output=False,
                    supports_verification=False,
                    calibrated_routing_supported=False,
                )
            )

    def _register(self, model: RegisteredModel) -> None:
        self.models[model.id] = model

    async def refresh_local_availability(
        self, *, ttl_seconds: float = 15.0
    ) -> set[str]:
        if (
            self._ollama is None
            or "ollama" not in self.providers
            or self.settings.neuroroute_cloud_mode == "cloud_only"
        ):
            self._ollama_live_models = set()
            return set()
        now = monotonic()
        if (
            self._ollama_live_models is not None
            and (now - self._ollama_checked_at) < ttl_seconds
        ):
            return self._ollama_live_models
        try:
            installed = await self._ollama.models()
            self._ollama_live_models = set(installed)
        except Exception:  # noqa: BLE001
            self._ollama_live_models = set()
        self._ollama_checked_at = monotonic()
        return self._ollama_live_models

    def list_models(
        self, *, refresh_ollama_cache: set[str] | None = None
    ) -> list[RegisteredModel]:
        live_ollama = (
            refresh_ollama_cache
            if refresh_ollama_cache is not None
            else self._ollama_live_models
        )
        items: list[RegisteredModel] = []
        for model in self.models.values():
            healthy = self.health.is_available(model.provider, model.id)
            if model.provider == "ollama":
                present = (
                    model.model_name in live_ollama
                    if live_ollama is not None
                    else False
                )
                available = healthy and present
            else:
                available = healthy
            measured = self.health.avg_latency_ms(model.provider, model.id)
            items.append(
                model.model_copy(
                    update={"available": available, "measured_latency_ms": measured}
                )
            )
        return items

    def candidates_for(
        self,
        *,
        modality: Modality = "text",
        tiers: tuple[ModelTier, ...] | None = None,
        require_streaming: bool = False,
    ) -> list[RegisteredModel]:
        result: list[RegisteredModel] = []
        for model in self.list_models():
            if not model.available:
                continue
            if modality not in model.modalities:
                continue
            if tiers is not None and model.tier not in tiers:
                continue
            if require_streaming and not model.supports_streaming:
                continue
            result.append(model)
        return result

    def get_provider(self, provider_name: str) -> ModelProvider:
        provider = self.providers.get(provider_name)
        if provider is None:
            raise ProviderError(
                "unavailable", f"Provider {provider_name} not configured"
            )
        return provider

    def has_any_cloud_provider(self) -> bool:
        return any(name != "ollama" for name in self.providers)
