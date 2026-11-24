"""Provider-neutral LLM interface. Routes and services depend only on this module."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel

from app.llm.prompts import Prompt


class LLMErrorKind(StrEnum):
    NOT_CONFIGURED = "not_configured"  # no API key / unknown provider
    AUTH = "auth"  # key rejected
    RATE_LIMITED = "rate_limited"  # quota or rate limit hit
    TIMEOUT = "timeout"
    BAD_REQUEST = "bad_request"  # we sent something the provider rejected (schema, model name)
    UPSTREAM = "upstream"  # provider/network failure, empty answer


class LLMError(Exception):
    """The only error type providers raise. `message` is for server logs, never for clients."""

    def __init__(self, kind: LLMErrorKind, message: str, *, provider: str = "") -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.provider = provider


@dataclass(frozen=True)
class LLMUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0


@dataclass(frozen=True)
class LLMResult:
    text: str
    provider: str
    model: str
    latency_ms: int
    usage: LLMUsage = field(default_factory=LLMUsage)
    finish_reason: str = ""
    usage_known: bool = True


class LLMProvider(Protocol):
    name: str
    model: str

    async def generate_json(self, prompt: Prompt, response_model: type[BaseModel]) -> LLMResult:
        """Return raw JSON text that should match `response_model`'s JSON Schema.

        The provider asks the LLM for structured output using that schema, but does NOT
        validate the answer; validation is the caller's job (one place, one rule).
        """
        ...

    def stream_json(
        self, prompt: Prompt, response_model: type[BaseModel]
    ) -> AsyncIterator[str | LLMResult]:
        """Same request as `generate_json`, streamed.

        Yields text fragments (`str`) as they arrive, then exactly one final `LLMResult`
        holding the full text and usage. Raises `LLMError` on failure. Callers enforce
        time limits between items; closing the iterator early cancels the upstream call.
        """
        ...
