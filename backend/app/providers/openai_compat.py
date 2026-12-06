"""OpenAI-compatible hosted provider adapter (Groq, OpenRouter, Together, custom HTTPS)."""

import asyncio
import base64
import json
from collections.abc import AsyncIterator
from time import perf_counter
from typing import Any

import httpx

from backend.app.providers.contracts import (
    AudioAttachment,
    EmbeddingResult,
    InferenceDelta,
    InferenceMessage,
    InferenceRequest,
    InferenceResult,
    ProviderError,
    TranscriptionResult,
)


def _format_messages(
    messages: tuple[InferenceMessage, ...], system_prompt: str | None
) -> list[dict[str, Any]]:
    formatted: list[dict[str, Any]] = []
    if system_prompt:
        formatted.append({"role": "system", "content": system_prompt})
    for msg in messages:
        if not msg.images:
            formatted.append({"role": msg.role, "content": msg.content})
        else:
            parts: list[dict[str, Any]] = [{"type": "text", "text": msg.content}]
            for img in msg.images:
                parts.append(
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{img.mime_type};base64,{img.data_base64}"
                        },
                    }
                )
            formatted.append({"role": msg.role, "content": parts})
    return formatted


class OpenAICompatibleProvider:
    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str,
        client: httpx.AsyncClient,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.name = name
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.client = client
        self._extra_headers = extra_headers or {}

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            **self._extra_headers,
        }

    @staticmethod
    def _classify_status(status: int) -> ProviderError:
        if status == 429:
            return ProviderError(
                "rate_limited",
                "Provider rate limit reached",
                retryable=True,
                status_code=429,
            )
        if status in {401, 403}:
            return ProviderError(
                "auth_error", "Provider authentication failed", status_code=status
            )
        if status in {500, 502, 503, 504}:
            return ProviderError(
                "unavailable",
                "Provider temporarily unavailable",
                retryable=True,
                status_code=status,
            )
        if status == 400 or status == 422:
            return ProviderError(
                "invalid_request",
                "Provider rejected request parameters",
                status_code=status,
            )
        return ProviderError(
            "provider_error", f"Provider returned HTTP {status}", status_code=status
        )

    async def generate(
        self, model_name: str, request: InferenceRequest
    ) -> InferenceResult:
        started = perf_counter()
        deadline = request.deadline or (asyncio.get_running_loop().time() + 60.0)
        body: dict[str, Any] = {
            "model": model_name,
            "messages": _format_messages(request.messages, request.system_prompt),
            "max_tokens": request.max_output_tokens,
            "temperature": request.temperature,
            "stream": False,
        }
        if request.json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            async with asyncio.timeout_at(deadline):
                response = await self.client.post(
                    f"{self.base_url}/chat/completions",
                    json=body,
                    headers=self._headers(),
                )
        except TimeoutError:
            raise ProviderError(
                "timeout", f"{self.name} request timed out", retryable=True
            ) from None
        except httpx.HTTPError:
            raise ProviderError(
                "unavailable", f"{self.name} connection failed", retryable=True
            ) from None
        if not response.is_success:
            raise self._classify_status(response.status_code)
        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            raise ProviderError("provider_error", f"{self.name} returned empty choices")
        choice = choices[0]
        raw_content = (choice.get("message") or {}).get("content")
        content = (
            raw_content
            if isinstance(raw_content, str)
            else str(raw_content)
            if isinstance(raw_content, (int, float))
            and not isinstance(raw_content, bool)
            else ""
        )
        if not content.strip():
            raise ProviderError("provider_error", f"{self.name} returned empty content")
        usage = data.get("usage") or {}
        in_tok = usage.get("prompt_tokens")
        out_tok = usage.get("completion_tokens")
        wall_ms = (perf_counter() - started) * 1000
        return InferenceResult(
            text=content.strip(),
            stop_reason=choice.get("finish_reason"),
            model=model_name,
            provider=self.name,
            input_tokens=in_tok if isinstance(in_tok, int) else None,
            output_tokens=out_tok if isinstance(out_tok, int) else None,
            wall_ms=wall_ms,
            ttft_ms=None,
            load_ms=None,
            generation_ms=wall_ms,
            cost_usd=None,
            cost_estimated=False,
            raw_usage_available=isinstance(in_tok, int) and isinstance(out_tok, int),
        )

    async def stream_generate(
        self, model_name: str, request: InferenceRequest
    ) -> AsyncIterator[InferenceDelta]:
        started = perf_counter()
        deadline = request.deadline or (asyncio.get_running_loop().time() + 60.0)
        ttft_ms: float | None = None
        chunks: list[str] = []
        stop_reason: str | None = None
        in_tok: int | None = None
        out_tok: int | None = None
        body: dict[str, Any] = {
            "model": model_name,
            "messages": _format_messages(request.messages, request.system_prompt),
            "max_tokens": request.max_output_tokens,
            "temperature": request.temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if request.json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            async with asyncio.timeout_at(deadline):
                async with self.client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    json=body,
                    headers=self._headers(),
                ) as response:
                    if not response.is_success:
                        await response.aread()
                        raise self._classify_status(response.status_code)
                    async for raw_line in response.aiter_lines():
                        line = raw_line.strip()
                        if not line or not line.startswith("data:"):
                            continue
                        payload_str = line[5:].strip()
                        if payload_str == "[DONE]":
                            break
                        try:
                            payload = json.loads(payload_str)
                        except json.JSONDecodeError:
                            continue
                        usage = payload.get("usage")
                        if isinstance(usage, dict):
                            if isinstance(usage.get("prompt_tokens"), int):
                                in_tok = usage["prompt_tokens"]
                            if isinstance(usage.get("completion_tokens"), int):
                                out_tok = usage["completion_tokens"]
                        choices = payload.get("choices") or []
                        if choices:
                            delta_obj = choices[0].get("delta") or {}
                            raw_piece = delta_obj.get("content")
                            text_piece = (
                                raw_piece
                                if isinstance(raw_piece, str)
                                else str(raw_piece)
                                if isinstance(raw_piece, (int, float))
                                and not isinstance(raw_piece, bool)
                                else ""
                            )
                            if text_piece:
                                if ttft_ms is None:
                                    ttft_ms = (perf_counter() - started) * 1000
                                chunks.append(text_piece)
                                yield InferenceDelta(text=text_piece, done=False)
                            if choices[0].get("finish_reason"):
                                stop_reason = str(choices[0]["finish_reason"])
        except ProviderError:
            raise
        except TimeoutError:
            raise ProviderError(
                "timeout", f"{self.name} stream timed out", retryable=True
            ) from None
        except httpx.HTTPError:
            raise ProviderError(
                "unavailable", f"{self.name} stream failed", retryable=True
            ) from None
        wall_ms = (perf_counter() - started) * 1000
        full_text = "".join(chunks).strip()
        if not full_text:
            raise ProviderError("provider_error", f"{self.name} returned empty stream")
        yield InferenceDelta(
            text="",
            done=True,
            result=InferenceResult(
                text=full_text,
                stop_reason=stop_reason,
                model=model_name,
                provider=self.name,
                input_tokens=in_tok,
                output_tokens=out_tok,
                wall_ms=wall_ms,
                ttft_ms=ttft_ms,
                load_ms=None,
                generation_ms=wall_ms,
                cost_usd=None,
                cost_estimated=False,
                raw_usage_available=in_tok is not None and out_tok is not None,
            ),
        )

    async def embed(
        self, model_name: str, texts: list[str], *, dimensions: int = 384
    ) -> EmbeddingResult:
        started = perf_counter()
        body: dict[str, Any] = {"model": model_name, "input": texts}
        if dimensions:
            body["dimensions"] = dimensions
        try:
            async with asyncio.timeout(30):
                response = await self.client.post(
                    f"{self.base_url}/embeddings",
                    json=body,
                    headers=self._headers(),
                )
        except TimeoutError:
            raise ProviderError(
                "timeout", f"{self.name} embeddings timed out", retryable=True
            ) from None
        except httpx.HTTPError:
            raise ProviderError(
                "unavailable", f"{self.name} embeddings unavailable", retryable=True
            ) from None
        if not response.is_success:
            raise self._classify_status(response.status_code)
        data = response.json()
        rows = sorted(data.get("data") or [], key=lambda item: item.get("index", 0))
        vectors = [row["embedding"] for row in rows]
        if len(vectors) != len(texts) or any(len(vec) != dimensions for vec in vectors):
            raise ProviderError("provider_error", "Unexpected embedding dimensions")
        usage = data.get("usage") or {}
        in_tok = usage.get("prompt_tokens")
        return EmbeddingResult(
            vectors=vectors,
            dimensions=dimensions,
            model=model_name,
            provider=self.name,
            wall_ms=(perf_counter() - started) * 1000,
            input_tokens=in_tok if isinstance(in_tok, int) else None,
        )

    async def transcribe(
        self, model_name: str, audio: AudioAttachment, *, deadline: float | None = None
    ) -> TranscriptionResult:
        started = perf_counter()
        limit = deadline or (asyncio.get_running_loop().time() + 45.0)
        raw_bytes = base64.b64decode(audio.data_base64, validate=True)
        files = {"file": (audio.filename, raw_bytes, audio.mime_type)}
        data = {"model": model_name, "response_format": "verbose_json"}
        try:
            async with asyncio.timeout_at(limit):
                response = await self.client.post(
                    f"{self.base_url}/audio/transcriptions",
                    files=files,
                    data=data,
                    headers=self._headers(),
                )
        except TimeoutError:
            raise ProviderError(
                "timeout", f"{self.name} transcription timed out", retryable=True
            ) from None
        except httpx.HTTPError:
            raise ProviderError(
                "unavailable", f"{self.name} transcription failed", retryable=True
            ) from None
        if not response.is_success:
            raise self._classify_status(response.status_code)
        payload = response.json()
        text = str(payload.get("text") or "").strip()
        if not text:
            raise ProviderError("provider_error", "Empty transcription returned")
        dur = payload.get("duration")
        return TranscriptionResult(
            text=text,
            language=payload.get("language"),
            duration_seconds=float(dur) if isinstance(dur, (int, float)) else None,
            model=model_name,
            provider=self.name,
            wall_ms=(perf_counter() - started) * 1000,
        )
