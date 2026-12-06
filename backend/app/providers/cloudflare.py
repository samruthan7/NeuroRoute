"""Cloudflare Workers AI provider adapter (text, vision, audio, 384-dim embeddings)."""

import asyncio
import base64
from collections.abc import AsyncIterator
from time import perf_counter
from typing import Any

import httpx

from backend.app.providers.contracts import (
    AudioAttachment,
    EmbeddingResult,
    InferenceDelta,
    InferenceRequest,
    InferenceResult,
    ProviderError,
    TranscriptionResult,
)
from backend.app.providers.openai_compat import OpenAICompatibleProvider


class CloudflareWorkersAIProvider:
    name = "cloudflare"

    def __init__(
        self, *, account_id: str, api_token: str, client: httpx.AsyncClient
    ) -> None:
        self.account_id = account_id
        self._api_token = api_token
        self.client = client
        self._openai = OpenAICompatibleProvider(
            name="cloudflare",
            base_url=f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1",
            api_key=api_token,
            client=client,
        )

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_token}"}

    async def generate(
        self, model_name: str, request: InferenceRequest
    ) -> InferenceResult:
        return await self._openai.generate(model_name, request)

    async def stream_generate(
        self, model_name: str, request: InferenceRequest
    ) -> AsyncIterator[InferenceDelta]:
        emitted = False
        try:
            async for delta in self._openai.stream_generate(model_name, request):
                if delta.text:
                    emitted = True
                yield delta
            return
        except ProviderError as exc:
            if emitted or exc.code not in {"invalid_request", "provider_error"}:
                raise
        res = await self.generate(model_name, request)
        yield InferenceDelta(text=res.text, done=False)
        yield InferenceDelta(text="", done=True, result=res)

    async def embed(
        self, model_name: str, texts: list[str], *, dimensions: int = 384
    ) -> EmbeddingResult:
        started = perf_counter()
        url = f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/run/{model_name}"
        try:
            async with asyncio.timeout(30):
                resp = await self.client.post(
                    url, json={"text": texts}, headers=self._headers()
                )
        except TimeoutError:
            raise ProviderError(
                "timeout", "Cloudflare embeddings timed out", retryable=True
            ) from None
        except httpx.HTTPError:
            raise ProviderError(
                "unavailable", "Cloudflare embeddings failed", retryable=True
            ) from None
        if not resp.is_success:
            raise self._openai._classify_status(resp.status_code)
        payload = resp.json()
        result: dict[str, Any] = payload.get("result") or {}
        vectors = result.get("data") or []
        if len(vectors) != len(texts) or any(len(v) != dimensions for v in vectors):
            raise ProviderError(
                "provider_error", "Unexpected Cloudflare embedding shape"
            )
        return EmbeddingResult(
            vectors=vectors,
            dimensions=dimensions,
            model=model_name,
            provider=self.name,
            wall_ms=(perf_counter() - started) * 1000,
        )

    async def transcribe(
        self, model_name: str, audio: AudioAttachment, *, deadline: float | None = None
    ) -> TranscriptionResult:
        started = perf_counter()
        limit = deadline or (asyncio.get_running_loop().time() + 45.0)
        url = f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/run/{model_name}"
        raw = base64.b64decode(audio.data_base64, validate=True)
        try:
            async with asyncio.timeout_at(limit):
                resp = await self.client.post(
                    url,
                    json={"audio": list(raw)},
                    headers=self._headers(),
                )
        except TimeoutError:
            raise ProviderError(
                "timeout", "Cloudflare Whisper timed out", retryable=True
            ) from None
        except httpx.HTTPError:
            raise ProviderError(
                "unavailable", "Cloudflare Whisper failed", retryable=True
            ) from None
        if not resp.is_success:
            raise self._openai._classify_status(resp.status_code)
        result = resp.json().get("result") or {}
        text = str(result.get("text") or "").strip()
        if not text:
            raise ProviderError("provider_error", "Empty Cloudflare transcription")
        return TranscriptionResult(
            text=text,
            language=None,
            duration_seconds=None,
            model=model_name,
            provider=self.name,
            wall_ms=(perf_counter() - started) * 1000,
        )
