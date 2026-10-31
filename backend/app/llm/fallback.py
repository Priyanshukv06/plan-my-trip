"""Tries providers in order, moving on when one is overloaded, slow, or rate limited.

Works across any providers (e.g. a big model then a small one, or Gemini then another vendor)
because it only relies on the `LLMProvider` interface and `LLMError.kind`.
"""

import logging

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
    def __init__(self, providers: list[LLMProvider]) -> None:
        if not providers:
            raise ValueError("FallbackProvider needs at least one provider")
        self._providers = providers
        self.name = providers[0].name
        self.model = " -> ".join(p.model for p in providers)

    async def generate_json(self, prompt: Prompt, response_model: type[BaseModel]) -> LLMResult:
        last_error: LLMError | None = None
        for index, provider in enumerate(self._providers):
            try:
                return await provider.generate_json(prompt, response_model)
            except LLMError as exc:
                if exc.kind not in FALLBACK_KINDS:
                    raise
                last_error = exc
                if index + 1 < len(self._providers):
                    logger.warning(
                        "%s:%s failed (%s), falling back to %s:%s",
                        provider.name,
                        provider.model,
                        exc.kind,
                        self._providers[index + 1].name,
                        self._providers[index + 1].model,
                    )
        assert last_error is not None
        raise last_error
