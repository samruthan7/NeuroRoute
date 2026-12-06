"""Adapter wrapping the serialized local Ollama dispatcher."""

import asyncio
import json
from collections.abc import AsyncIterator
from time import perf_counter

import httpx

from backend.app.adapters.contracts import ExecutionContext
from backend.app.adapters.ollama import Ollama
from backend.app.providers.contracts import (
    AudioAttachment,
    EmbeddingResult,
    InferenceDelta,
    InferenceRequest,
    InferenceResult,
    ProviderError,
    TranscriptionResult,
)
from backend.app.schemas import (
    EmbeddingInput,
    EmbeddingOutput,
    GenerationInput,
    GenerationOutput,
    RunBudgetV1,
)


class OllamaProvider:
    name = "ollama"

    def __init__(self, ollama: Ollama) -> None:
        self.ollama = ollama

    @staticmethod
    def _flatten_prompt(request: InferenceRequest) -> str:
        parts: list[str] = []
        for message in request.messages:
            if message.role == "system":
                parts.append(f"System: {message.content}")
            elif message.role == "assistant":
                parts.append(f"Assistant: {message.content}")
            else:
                parts.append(message.content)
        prompt = "\n\n".join(parts).strip()
        return prompt[:768] if len(prompt) > 768 else prompt

    async def generate(
        self, model_name: str, request: InferenceRequest
    ) -> InferenceResult:
        if any(msg.images for msg in request.messages):
            raise ProviderError(
                "unsupported", "Local Ollama profile has no vision model"
            )
        deadline = request.deadline or (asyncio.get_running_loop().time() + 90.0)
        prompt = self._flatten_prompt(request)
        if not prompt:
            raise ProviderError("invalid_request", "Empty prompt")
        max_tokens = min(
            request.max_output_tokens, self.ollama.settings.ollama_num_predict
        )
        result = await self.ollama.execute(
            GenerationInput(text=prompt),
            ExecutionContext(
                deadline=deadline,
                budget=RunBudgetV1(
                    deadline_seconds=min(
                        120.0, max(1.0, deadline - asyncio.get_running_loop().time())
                    ),
                    max_output_tokens=max(1, min(256, max_tokens)),
                ),
                max_attempts=1,
            ),
            model=model_name,
        )
        attempt = result.attempts[-1]
        if not isinstance(result.output, GenerationOutput):
            code = attempt.error_code or "provider_error"
            mapped = (
                "timeout"
                if code == "deadline"
                else "rate_limited"
                if code == "provider_busy"
                else "unavailable"
                if code == "unavailable"
                else "provider_error"
            )
            raise ProviderError(
                mapped,
                f"Ollama execution failed: {code}",
                retryable=mapped in {"rate_limited", "unavailable"},
            )
        timing = attempt.timing
        return InferenceResult(
            text=result.output.answer,
            stop_reason=result.output.stop_reason,
            model=model_name,
            provider=self.name,
            input_tokens=timing.input_tokens,
            output_tokens=timing.output_tokens,
            wall_ms=timing.wall_ms,
            ttft_ms=None,
            load_ms=(timing.load_ns / 1e6) if timing.load_ns is not None else None,
            generation_ms=(
                timing.generation_ns / 1e6 if timing.generation_ns is not None else None
            ),
            cost_usd=None,
            cost_estimated=False,
            raw_usage_available=timing.input_tokens is not None
            and timing.output_tokens is not None,
        )

    async def stream_generate(
        self, model_name: str, request: InferenceRequest
    ) -> AsyncIterator[InferenceDelta]:
        if any(msg.images for msg in request.messages):
            raise ProviderError(
                "unsupported", "Local Ollama profile has no vision model"
            )
        deadline = request.deadline or (asyncio.get_running_loop().time() + 90.0)
        started = perf_counter()
        ttft_ms: float | None = None
        chunks: list[str] = []
        final_data: dict = {}
        body = {
            "model": model_name,
            "messages": [
                *(
                    [{"role": "system", "content": request.system_prompt}]
                    if request.system_prompt
                    else []
                ),
                *[
                    {"role": message.role, "content": message.content}
                    for message in request.messages
                ],
            ],
            "stream": True,
            "keep_alive": "2m",
            "options": self.ollama.options(request.max_output_tokens),
        }
        if request.json_mode:
            body["format"] = "json"
        try:
            async with (
                asyncio.timeout_at(deadline),
                self.ollama.permit,
                self.ollama.client.stream("POST", "/api/chat", json=body) as resp,
            ):
                if resp.status_code in {429, 503}:
                    raise ProviderError(
                        "rate_limited",
                        "Ollama busy",
                        retryable=True,
                        status_code=resp.status_code,
                    )
                if resp.status_code == 404:
                    raise ProviderError(
                        "unavailable", "Ollama model not found", status_code=404
                    )
                if not resp.is_success:
                    raise ProviderError(
                        "provider_error", "Ollama error", status_code=resp.status_code
                    )
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    payload = json.loads(line)
                    delta = str(payload.get("message", {}).get("content") or "")
                    if delta:
                        if ttft_ms is None:
                            ttft_ms = (perf_counter() - started) * 1000
                        chunks.append(delta)
                        yield InferenceDelta(text=delta, done=False)
                    if payload.get("done") is True:
                        final_data = payload
                        break
        except ProviderError:
            raise
        except TimeoutError:
            raise ProviderError("timeout", "Ollama streaming timed out") from None
        except httpx.HTTPError:
            raise ProviderError(
                "unavailable", "Ollama unavailable", retryable=True
            ) from None
        wall_ms = (perf_counter() - started) * 1000
        load_ns = final_data.get("load_duration")
        eval_ns = final_data.get("eval_duration")
        in_tok = final_data.get("prompt_eval_count")
        out_tok = final_data.get("eval_count")
        yield InferenceDelta(
            text="",
            done=True,
            result=InferenceResult(
                text="".join(chunks).strip(),
                stop_reason=final_data.get("done_reason"),
                model=model_name,
                provider=self.name,
                input_tokens=in_tok if isinstance(in_tok, int) else None,
                output_tokens=out_tok if isinstance(out_tok, int) else None,
                wall_ms=wall_ms,
                ttft_ms=ttft_ms,
                load_ms=(load_ns / 1e6) if isinstance(load_ns, int) else None,
                generation_ms=(eval_ns / 1e6) if isinstance(eval_ns, int) else None,
                cost_usd=None,
                cost_estimated=False,
                raw_usage_available=isinstance(in_tok, int)
                and isinstance(out_tok, int),
            ),
        )

    async def embed(
        self, model_name: str, texts: list[str], *, dimensions: int = 384
    ) -> EmbeddingResult:
        if dimensions != 384:
            raise ProviderError("unsupported", "MiniLM only supports 384 dimensions")
        deadline = asyncio.get_running_loop().time() + 45.0
        result = await self.ollama.execute(
            EmbeddingInput(texts=texts[:8]),
            ExecutionContext(deadline=deadline, budget=RunBudgetV1(), max_attempts=1),
            model=model_name,
        )
        attempt = result.attempts[-1]
        if not isinstance(result.output, EmbeddingOutput):
            raise ProviderError(
                "unavailable",
                f"Ollama embedding failed: {attempt.error_code}",
                retryable=True,
            )
        return EmbeddingResult(
            vectors=result.output.vectors,
            dimensions=384,
            model=model_name,
            provider=self.name,
            wall_ms=attempt.timing.wall_ms,
            input_tokens=attempt.timing.input_tokens,
        )

    async def transcribe(
        self, model_name: str, audio: AudioAttachment, *, deadline: float | None = None
    ) -> TranscriptionResult:
        raise ProviderError(
            "unsupported", "Local Ollama profile does not support audio"
        )
