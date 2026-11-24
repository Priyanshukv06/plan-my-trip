"""Gemini adapter built on the official Google Gen AI SDK (`google-genai`)."""

import asyncio
import time
from collections.abc import AsyncIterator
from typing import Any

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from app.llm.base import LLMError, LLMErrorKind, LLMResult, LLMUsage
from app.llm.prompts import Prompt


def kind_for_status(status: int | None) -> LLMErrorKind:
    if status in (401, 403):
        return LLMErrorKind.AUTH
    if status == 429:
        return LLMErrorKind.RATE_LIMITED
    if status in (408, 504):
        return LLMErrorKind.TIMEOUT
    if status in (400, 404, 422):  # 404 usually means a retired or misspelled model name
        return LLMErrorKind.BAD_REQUEST
    return LLMErrorKind.UPSTREAM


def _usage(meta: Any) -> LLMUsage:
    if meta is None:
        return LLMUsage()
    return LLMUsage(
        input_tokens=meta.prompt_token_count or 0,
        output_tokens=meta.candidates_token_count or 0,
        thinking_tokens=meta.thoughts_token_count or 0,
    )


def _finish_reason(response: Any) -> str:
    candidate = response.candidates[0] if response.candidates else None
    return str(candidate.finish_reason) if candidate and candidate.finish_reason else ""


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float,
        max_output_tokens: int,
        first_chunk_timeout_seconds: float | None = None,
        client: genai.Client | None = None,
    ) -> None:
        self.model = model
        self._timeout_seconds = timeout_seconds
        # A healthy stream starts within seconds; waiting the full timeout for the first chunk
        # just delays the fallback to another model.
        self._first_chunk_timeout = first_chunk_timeout_seconds or timeout_seconds
        self._max_output_tokens = max_output_tokens
        self._client = client or genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def _error(self, kind: LLMErrorKind, message: str) -> LLMError:
        return LLMError(kind, f"[{self.name}:{self.model}] {message}", provider=self.name)

    def _translate(self, exc: BaseException) -> LLMError:
        if isinstance(exc, LLMError):
            return exc
        if isinstance(exc, TimeoutError):
            return self._error(LLMErrorKind.TIMEOUT, f"no answer in {self._timeout_seconds}s")
        if isinstance(exc, errors.APIError):
            return self._error(kind_for_status(exc.code), f"API error {exc.code}")
        # Network failures surface as various transport exceptions.
        return self._error(LLMErrorKind.UPSTREAM, f"request failed: {type(exc).__name__}")

    def _config(
        self, prompt: Prompt, response_model: type[BaseModel]
    ) -> types.GenerateContentConfig:
        return types.GenerateContentConfig(
            system_instruction=prompt.system,
            response_mime_type="application/json",
            response_json_schema=response_model.model_json_schema(),
            max_output_tokens=self._max_output_tokens,
        )

    async def generate_json(self, prompt: Prompt, response_model: type[BaseModel]) -> LLMResult:
        started = time.perf_counter()
        try:
            async with asyncio.timeout(self._timeout_seconds):
                response = await self._client.aio.models.generate_content(
                    model=self.model,
                    contents=prompt.user,
                    config=self._config(prompt, response_model),
                )
        except Exception as exc:
            raise self._translate(exc) from exc

        text = response.text or ""
        finish_reason = _finish_reason(response)
        if not text.strip():
            raise self._error(LLMErrorKind.UPSTREAM, f"empty answer (finish={finish_reason})")
        return LLMResult(
            text=text,
            provider=self.name,
            model=self.model,
            latency_ms=round((time.perf_counter() - started) * 1000),
            usage=_usage(response.usage_metadata),
            usage_known=response.usage_metadata is not None,
            finish_reason=finish_reason,
        )

    async def stream_json(
        self, prompt: Prompt, response_model: type[BaseModel]
    ) -> AsyncIterator[str | LLMResult]:
        started = time.perf_counter()
        parts: list[str] = []
        usage, finish_reason = LLMUsage(), ""
        iterator = None
        usage_known = False
        try:
            # A short limit for the first chunk, then the normal limit for every gap between
            # chunks: a stuck model fails fast, a long healthy stream keeps going.
            async with asyncio.timeout(self._first_chunk_timeout):
                stream = await self._client.aio.models.generate_content_stream(
                    model=self.model,
                    contents=prompt.user,
                    config=self._config(prompt, response_model),
                )
                iterator = aiter(stream)
                first: Any = await anext(iterator, None)
            pending = [first] if first is not None else []
            while True:
                if pending:
                    chunk = pending.pop()
                else:
                    try:
                        async with asyncio.timeout(self._timeout_seconds):
                            chunk = await anext(iterator)
                    except StopAsyncIteration:
                        break
                if chunk.usage_metadata is not None:
                    usage_known = True
                    usage = _usage(chunk.usage_metadata)
                finish_reason = _finish_reason(chunk) or finish_reason
                if chunk.text:
                    parts.append(chunk.text)
                    yield chunk.text
        except Exception as exc:
            raise self._translate(exc) from exc
        finally:
            close = getattr(iterator, "aclose", None)
            if close is not None:
                await close()

        text = "".join(parts)
        if not text.strip():
            raise self._error(LLMErrorKind.UPSTREAM, f"empty stream (finish={finish_reason})")
        yield LLMResult(
            text=text,
            provider=self.name,
            model=self.model,
            latency_ms=round((time.perf_counter() - started) * 1000),
            usage=usage,
            usage_known=usage_known,
            finish_reason=finish_reason,
        )

    async def aclose(self) -> None:
        await self._client.aio.aclose()
