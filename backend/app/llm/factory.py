"""Chooses the LLM provider from settings. Adding a provider = one new adapter + one branch."""

from functools import cache

from app.config import Settings
from app.llm.base import LLMError, LLMErrorKind, LLMProvider
from app.llm.fallback import FallbackProvider
from app.llm.gemini import GeminiProvider


@cache
def _gemini(
    api_key: str, model: str, timeout: float, first_chunk_timeout: float, max_tokens: int
) -> GeminiProvider:
    # Cached so the SDK client (and its connection pool) is created once per config.
    return GeminiProvider(
        api_key=api_key,
        model=model,
        timeout_seconds=timeout,
        first_chunk_timeout_seconds=first_chunk_timeout,
        max_output_tokens=max_tokens,
    )


def build_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "gemini":
        if not settings.llm_configured or settings.gemini_api_key is None:
            raise LLMError(LLMErrorKind.NOT_CONFIGURED, "GEMINI_API_KEY is not set")
        key = settings.gemini_api_key.get_secret_value()
        models = list(dict.fromkeys([settings.gemini_model, *settings.gemini_fallback_model_list]))
        providers: list[LLMProvider] = [
            _gemini(
                key,
                model,
                settings.llm_timeout_seconds,
                settings.llm_first_chunk_timeout_seconds,
                settings.llm_max_output_tokens,
            )
            for model in models
        ]
        return providers[0] if len(providers) == 1 else FallbackProvider(providers)
    raise LLMError(LLMErrorKind.NOT_CONFIGURED, f"unknown LLM_PROVIDER {settings.llm_provider!r}")
