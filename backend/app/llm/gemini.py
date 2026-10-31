"""Gemini adapter built on the official Google Gen AI SDK (`google-genai`)."""

import asyncio
import time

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


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float,
        max_output_tokens: int,
        client: genai.Client | None = None,
    ) -> None:
        self.model = model
        self._timeout_seconds = timeout_seconds
        self._max_output_tokens = max_output_tokens
        self._client = client or genai.Client(api_key=api_key)

    def _error(self, kind: LLMErrorKind, message: str) -> LLMError:
        return LLMError(kind, f"[{self.name}:{self.model}] {message}", provider=self.name)

    async def generate_json(self, prompt: Prompt, response_model: type[BaseModel]) -> LLMResult:
        config = types.GenerateContentConfig(
            system_instruction=prompt.system,
            response_mime_type="application/json",
            response_json_schema=response_model.model_json_schema(),
            max_output_tokens=self._max_output_tokens,
        )
        started = time.perf_counter()
        try:
            async with asyncio.timeout(self._timeout_seconds):
                response = await self._client.aio.models.generate_content(
                    model=self.model, contents=prompt.user, config=config
                )
        except TimeoutError as exc:
            raise self._error(
                LLMErrorKind.TIMEOUT, f"no answer in {self._timeout_seconds}s"
            ) from exc
        except errors.APIError as exc:
            raise self._error(kind_for_status(exc.code), f"API error {exc.code}: {exc}") from exc
        except Exception as exc:  # network failures surface as various transport exceptions
            raise self._error(LLMErrorKind.UPSTREAM, f"request failed: {exc!r}") from exc

        latency_ms = round((time.perf_counter() - started) * 1000)
        text = response.text or ""
        candidate = response.candidates[0] if response.candidates else None
        finish_reason = (
            str(candidate.finish_reason) if candidate and candidate.finish_reason else ""
        )
        if not text.strip():
            raise self._error(LLMErrorKind.UPSTREAM, f"empty answer (finish={finish_reason})")

        meta = response.usage_metadata
        usage = LLMUsage(
            input_tokens=(meta.prompt_token_count or 0) if meta else 0,
            output_tokens=(meta.candidates_token_count or 0) if meta else 0,
            thinking_tokens=(meta.thoughts_token_count or 0) if meta else 0,
        )
        return LLMResult(
            text=text,
            provider=self.name,
            model=self.model,
            latency_ms=latency_ms,
            usage=usage,
            finish_reason=finish_reason,
        )
