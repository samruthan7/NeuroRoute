"""Provider-neutral inference layer."""

from backend.app.providers.contracts import (
    AudioAttachment,
    EmbeddingResult,
    ImageAttachment,
    InferenceDelta,
    InferenceMessage,
    InferenceRequest,
    InferenceResult,
    Modality,
    ModelTier,
    ProviderError,
    ProviderHealthSnapshot,
    RegisteredModel,
    TaskCategory,
    TranscriptionResult,
)
from backend.app.providers.health import ProviderHealthTracker
from backend.app.providers.registry import ModelProviderRegistry

__all__ = [
    "AudioAttachment",
    "EmbeddingResult",
    "ImageAttachment",
    "InferenceDelta",
    "InferenceMessage",
    "InferenceRequest",
    "InferenceResult",
    "Modality",
    "ModelProviderRegistry",
    "ModelTier",
    "ProviderError",
    "ProviderHealthSnapshot",
    "ProviderHealthTracker",
    "RegisteredModel",
    "TaskCategory",
    "TranscriptionResult",
]
