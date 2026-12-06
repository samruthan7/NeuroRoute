"""Google Gemini REST API provider adapter (text, vision, audio, 384-dim embeddings)."""

import asyncio
import json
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

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, client: httpx.AsyncClient) -> None:
        self._api_key = api_key
        self.client = client

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self._api_key, "Content-Type": "application/json"}

    @staticmethod
    def _classify_status(status: int) -> ProviderError:
        if status == 429:
            return ProviderError(
                "rate_limited",
                "Gemini rate limit reached",
                retryable=True,
                status_code=429,
            )
        if status in {401, 403}:
            return ProviderError(
                "auth_error", "Gemini authentication failed", status_code=status
            )
        if status in {500, 502, 503, 504}:
            return ProviderError(
                "unavailable",
                "Gemini service unavailable",
                retryable=True,
                status_code=status,
            )
        return ProviderError(
            "provider_error", f"Gemini returned HTTP {status}", status_code=status
        )

    @staticmethod
    def _payload(request: InferenceRequest) -> dict[str, Any]:
        contents: list[dict[str, Any]] = []
        system_parts: list[dict[str, str]] = []
        if request.system_prompt:
            system_parts.append({"text": request.system_prompt})
        for msg in request.messages:
            if msg.role == "system":
                system_parts.append({"text": msg.content})
                continue
            parts: list[dict[str, Any]] = [{"text": msg.content}]
            for img in msg.images:
                parts.append(
                    {"inlineData": {"mimeType": img.mime_type, "data": img.data_base64}}
                )
            contents.append(
                {
                    "role": "model" if msg.role == "assistant" else "user",
                    "parts": parts,
                }
            )
        gen_config: dict[str, Any] = {
            "maxOutputTokens": request.max_output_tokens,
            "temperature": request.temperature,
        }
        if request.json_mode:
            gen_config["responseMimeType"] = "application/json"
        payload: dict[str, Any] = {"contents": contents, "generationConfig": gen_config}
        if system_parts:
            payload["systemInstruction"] = {"parts": system_parts}
        return payload

    @staticmethod
    def _extract_text(data: dict[str, Any]) -> tuple[str, str | None]:
        candidates = data.get("candidates") or []
        if not candidates:
            return "", None
        cand = candidates[0]
        parts = (cand.get("content") or {}).get("parts") or []
        text = "".join(
            str(part.get("text") or "") for part in parts if isinstance(part, dict)
        )
        return text, cand.get("finishReason")

    async def generate(
        self, model_name: str, request: InferenceRequest
    ) -> InferenceResult:
        started = perf_counter()
        deadline = request.deadline or (asyncio.get_running_loop().time() + 60.0)
        url = f"{GEMINI_BASE}/models/{model_name}:generateContent"
        try:
            async with asyncio.timeout_at(deadline):
                response = await self.client.post(
                    url, json=self._payload(request), headers=self._headers()
                )
        except TimeoutError:
            raise ProviderError(
                "timeout", "Gemini request timed out", retryable=True
            ) from None
        except httpx.HTTPError:
            raise ProviderError(
                "unavailable", "Gemini connection failed", retryable=True
            ) from None
        if not response.is_success:
            raise self._classify_status(response.status_code)
        data = response.json()
        text, finish = self._extract_text(data)
        if not text.strip():
            raise ProviderError("provider_error", "Gemini returned empty text")
        usage = data.get("usageMetadata") or {}
        in_tok = usage.get("promptTokenCount")
        out_tok = usage.get("candidatesTokenCount")
        wall_ms = (perf_counter() - started) * 1000
        return InferenceResult(
            text=text.strip(),
            stop_reason=finish,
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
        finish: str | None = None
        in_tok: int | None = None
        out_tok: int | None = None
        url = f"{GEMINI_BASE}/models/{model_name}:streamGenerateContent?alt=sse"
        try:
            async with asyncio.timeout_at(deadline):
                async with self.client.stream(
                    "POST", url, json=self._payload(request), headers=self._headers()
                ) as response:
                    if not response.is_success:
                        await response.aread()
                        raise self._classify_status(response.status_code)
                    async for raw_line in response.aiter_lines():
                        line = raw_line.strip()
                        if not line or not line.startswith("data:"):
                            continue
                        try:
                            data = json.loads(line[5:].strip())
                        except json.JSONDecodeError:
                            continue
                        text_piece, reason = self._extract_text(data)
                        if reason:
                            finish = str(reason)
                        usage = data.get("usageMetadata") or {}
                        if isinstance(usage.get("promptTokenCount"), int):
                            in_tok = usage["promptTokenCount"]
                        if isinstance(usage.get("candidatesTokenCount"), int):
                            out_tok = usage["candidatesTokenCount"]
                        if text_piece:
                            if ttft_ms is None:
                                ttft_ms = (perf_counter() - started) * 1000
                            chunks.append(text_piece)
                            yield InferenceDelta(text=text_piece, done=False)
        except ProviderError:
            raise
        except TimeoutError:
            raise ProviderError(
                "timeout", "Gemini stream timed out", retryable=True
            ) from None
        except httpx.HTTPError:
            raise ProviderError(
                "unavailable", "Gemini stream failed", retryable=True
            ) from None
        wall_ms = (perf_counter() - started) * 1000
        full_text = "".join(chunks).strip()
        if not full_text:
            raise ProviderError("provider_error", "Gemini returned empty stream")
        yield InferenceDelta(
            text="",
            done=True,
            result=InferenceResult(
                text=full_text,
                stop_reason=finish,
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
        url = f"{GEMINI_BASE}/models/{model_name}:batchEmbedContents"
        requests_body = [
            {
                "model": f"models/{model_name}",
                "content": {"parts": [{"text": text}]},
                "outputDimensionality": dimensions,
            }
            for text in texts
        ]
        try:
            async with asyncio.timeout(30):
                response = await self.client.post(
                    url, json={"requests": requests_body}, headers=self._headers()
                )
        except TimeoutError:
            raise ProviderError(
                "timeout", "Gemini embeddings timed out", retryable=True
            ) from None
        except httpx.HTTPError:
            raise ProviderError(
                "unavailable", "Gemini embeddings failed", retryable=True
            ) from None
        if not response.is_success:
            raise self._classify_status(response.status_code)
        data = response.json()
        embeddings = data.get("embeddings") or []
        vectors = [row.get("values") or [] for row in embeddings]
        if len(vectors) != len(texts) or any(len(vec) != dimensions for vec in vectors):
            raise ProviderError(
                "provider_error", "Unexpected Gemini embedding dimensions"
            )
        return EmbeddingResult(
            vectors=vectors,
            dimensions=dimensions,
            model=model_name,
            provider=self.name,
            wall_ms=(perf_counter() - started) * 1000,
            input_tokens=None,
        )

    async def transcribe(
        self, model_name: str, audio: AudioAttachment, *, deadline: float | None = None
    ) -> TranscriptionResult:
        started = perf_counter()
        limit = deadline or (asyncio.get_running_loop().time() + 45.0)
        url = f"{GEMINI_BASE}/models/{model_name}:generateContent"
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": "Transcribe the spoken audio accurately. Output only the verbatim transcript text."
                        },
                        {
                            "inlineData": {
                                "mimeType": audio.mime_type,
                                "data": audio.data_base64,
                            }
                        },
                    ],
                }
            ],
            "generationConfig": {"temperature": 0.0, "maxOutputTokens": 2048},
        }
        try:
            async with asyncio.timeout_at(limit):
                response = await self.client.post(
                    url, json=payload, headers=self._headers()
                )
        except TimeoutError:
            raise ProviderError(
                "timeout", "Gemini audio timed out", retryable=True
            ) from None
        except httpx.HTTPError:
            raise ProviderError(
                "unavailable", "Gemini audio failed", retryable=True
            ) from None
        if not response.is_success:
            raise self._classify_status(response.status_code)
        text, _ = self._extract_text(response.json())
        if not text.strip():
            raise ProviderError("provider_error", "Empty Gemini transcription")
        return TranscriptionResult(
            text=text.strip(),
            language=None,
            duration_seconds=None,
            model=model_name,
            provider=self.name,
            wall_ms=(perf_counter() - started) * 1000,
        )
