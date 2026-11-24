"""Tries providers in order, moving on when one is overloaded, slow, or rate limited.

Works across any providers (e.g. a big model then a small one, or Gemini then another vendor)
because it only relies on the `LLMProvider` interface and `LLMError.kind`.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import aclosing

from pydantic import BaseModel

from app.llm.base import LLMError, LLMErrorKind, LLMProvider, LLMResult
from app.llm.prompts import Prompt

logger = logging.getLogger(__name__)

# Worth trying another model for these. AUTH / NOT_CONFIGURED would fail the same way everywhere.
FALLBACK_KINDS = frozenset(
    {
        LLMErrorKind.UPSTREAM,  # 5xx, "model overloaded", empty answer
        LLMErrorKind.TIMEOUT,
        LLMErrorKind.RATE_LIMITED,  # free-tier quotas are per model
        LLMErrorKind.BAD_REQUEST,  # e.g. 404 retired model name
    }
)


class FallbackProvider:
    async def aclose(self):
        for provider in self._providers:
            close = getattr(provider, "aclose", None)
            if close:
                await close()

    def __init__(self, providers: list[LLMProvider]) -> None:
        if not providers:
            raise ValueError("FallbackProvider needs at least one provider")
        self._providers = providers
        self.name = providers[0].name
        self.model = " -> ".join(p.model for p in providers)

    def _should_fall_back(self, index: int, exc: LLMError) -> bool:
        if exc.kind not in FALLBACK_KINDS or index + 1 == len(self._providers):
            return False
        current, nxt = self._providers[index], self._providers[index + 1]
        from app.services.usage import current_ledger

        ledger = current_ledger.get()
        if ledger is not None:
            ledger.fallbacks += 1
        logger.warning(
            "%s:%s failed (%s), falling back to %s:%s",
            current.name,
            current.model,
            exc.kind,
            nxt.name,
            nxt.model,
        )
        return True

    async def generate_json(self, prompt: Prompt, response_model: type[BaseModel]) -> LLMResult:
        for index, provider in enumerate(self._providers):
            try:
                return await provider.generate_json(prompt, response_model)
            except LLMError as exc:
                if not self._should_fall_back(index, exc):
                    raise
        raise AssertionError("unreachable")

    async def stream_json(
        self, prompt: Prompt, response_model: type[BaseModel]
    ) -> AsyncIterator[str | LLMResult]:
        for index, provider in enumerate(self._providers):
            started = False
            try:
                async with aclosing(provider.stream_json(prompt, response_model)) as stream:
                    async for item in stream:
                        started = True
                        yield item
                return
            except LLMError as exc:
                # Once text has reached the caller it can't be taken back, so switching
                # models is only possible before the first fragment.
                if started or not self._should_fall_back(index, exc):
                    raise
