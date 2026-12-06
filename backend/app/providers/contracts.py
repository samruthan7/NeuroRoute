"""Provider-neutral inference contracts for NeuroRoute."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import Field

from backend.app.schemas import Contract

ModelTier = Literal[
    "tier0_deterministic", "tier1_fast", "tier2_strong", "tier3_specialized"
]
Modality = Literal["text", "vision", "audio", "embedding"]
TaskCategory = Literal[
    "general_qa",
    "math_symbolic",
    "coding",
    "document_qa",
    "data_analysis",
    "vision",
    "audio",
    "multi_step_reasoning",
    "structured_output",
]


class ImageAttachment(Contract):
    mime_type: Literal["image/png", "image/jpeg", "image/webp", "image/gif"]
    data_base64: str = Field(min_length=4, max_length=6_000_000)
    filename: str = Field(default="image", max_length=128)


class AudioAttachment(Contract):
    mime_type: Literal[
        "audio/wav",
        "audio/mpeg",
        "audio/mp3",
        "audio/mp4",
        "audio/webm",
        "audio/ogg",
        "audio/flac",
    ]
    data_base64: str = Field(min_length=4, max_length=12_000_000)
    filename: str = Field(default="audio.webm", max_length=128)


class InferenceMessage(Contract):
    role: Literal["system", "user", "assistant"]
    content: str = Field(max_length=24_000)
    images: tuple[ImageAttachment, ...] = ()


class InferenceRequest(Contract):
    messages: tuple[InferenceMessage, ...] = Field(min_length=1, max_length=32)
    system_prompt: str | None = Field(default=None, max_length=4096)
    max_output_tokens: int = Field(default=512, ge=1, le=4096)
    temperature: float = Field(default=0.2, ge=0.0, le=1.5)
    json_mode: bool = False
    deadline: float | None = None


class InferenceResult(Contract):
    text: str
    stop_reason: str | None = None
    model: str
    provider: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    wall_ms: float
    ttft_ms: float | None = None
    load_ms: float | None = None
    generation_ms: float | None = None
    cost_usd: float | None = None
    cost_estimated: bool = False
    raw_usage_available: bool = False


class InferenceDelta(Contract):
    text: str = ""
    done: bool = False
    result: InferenceResult | None = None


class EmbeddingResult(Contract):
    vectors: list[list[float]]
    dimensions: int
    model: str
    provider: str
    wall_ms: float
    input_tokens: int | None = None


class TranscriptionResult(Contract):
    text: str
    language: str | None = None
    duration_seconds: float | None = None
    model: str
    provider: str
    wall_ms: float


class RegisteredModel(Contract):
    id: str
    model_name: str
    provider: str
    tier: ModelTier
    modalities: tuple[Modality, ...]
    task_categories: tuple[TaskCategory, ...]
    context_limit: int
    max_output_tokens: int
    estimated_latency_ms: float
    measured_latency_ms: float | None = None
    pricing_input_per_1m: float | None = None
    pricing_output_per_1m: float | None = None
    pricing_available: bool = False
    available: bool = True
    supports_streaming: bool = True
    supports_structured_output: bool = True
    supports_verification: bool = True
    calibrated_routing_supported: bool = False
    limitations: tuple[str, ...] = ()


class ProviderError(Exception):
    def __init__(
        self,
        code: Literal[
            "rate_limited",
            "unavailable",
            "timeout",
            "auth_error",
            "invalid_request",
            "provider_error",
            "unsupported",
        ],
        message: str,
        *,
        retryable: bool = False,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable
        self.status_code = status_code


@dataclass(frozen=True)
class ProviderHealthSnapshot:
    provider: str
    model_id: str
    circuit_state: Literal["closed", "open", "half_open"]
    recent_requests: int
    recent_errors: int
    rate_limit_hits: int
    error_rate: float
    avg_latency_ms: float | None
    last_latency_ms: float | None
    last_error_code: str | None
    available: bool


class ModelProvider(Protocol):
    name: str

    async def generate(
        self, model_name: str, request: InferenceRequest
    ) -> InferenceResult: ...

    def stream_generate(
        self, model_name: str, request: InferenceRequest
    ) -> AsyncIterator[InferenceDelta]: ...

    async def embed(
        self, model_name: str, texts: list[str], *, dimensions: int = 384
    ) -> EmbeddingResult: ...

    async def transcribe(
        self, model_name: str, audio: AudioAttachment, *, deadline: float | None = None
    ) -> TranscriptionResult: ...
