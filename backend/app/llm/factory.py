"""Chooses the LLM provider from settings. Adding a provider = one new adapter + one branch."""

from functools import cache

from app.config import Settings
from app.llm.base import LLMError, LLMErrorKind, LLMProvider
from app.llm.gemini import GeminiProvider


@cache
def _gemini(api_key: str, model: str, timeout: float, max_tokens: int) -> GeminiProvider:
    # Cached so the SDK client (and its connection pool) is created once per config.
    return GeminiProvider(
        api_key=api_key, model=model, timeout_seconds=timeout, max_output_tokens=max_tokens
    )


def build_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "gemini":
        if not settings.llm_configured or settings.gemini_api_key is None:
            raise LLMError(LLMErrorKind.NOT_CONFIGURED, "GEMINI_API_KEY is not set")
        return _gemini(
            settings.gemini_api_key.get_secret_value(),
            settings.gemini_model,
            settings.llm_timeout_seconds,
            settings.llm_max_output_tokens,
        )
    raise LLMError(LLMErrorKind.NOT_CONFIGURED, f"unknown LLM_PROVIDER {settings.llm_provider!r}")
