"""Application settings, loaded from environment variables and the repo-root `.env` file."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> repo root is two levels up from this file's folder.
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM provider selection. Only "gemini" exists for now; the name is kept in
    # config so other providers can be added later without code changes elsewhere.
    llm_provider: str = "gemini"
    gemini_api_key: SecretStr | None = None
    # Model names get retired; keep this in .env, never hard-coded in logic.
    gemini_model: str = "gemini-flash-latest"
    # Tried in order when the main model is overloaded, slow, or rate limited. Empty = off.
    gemini_fallback_models: str = "gemini-flash-lite-latest"
    # Per model attempt. The whole request is also capped (see itinerary_service).
    llm_timeout_seconds: float = 40.0
    # Streaming only: max wait for the FIRST chunk. Healthy streams start in 1-3 s, so a short
    # limit moves on to the fallback model quickly when the main one is overloaded.
    llm_first_chunk_timeout_seconds: float = 15.0
    # Upper bound on answer size (cost control). Long trips need roughly 1k tokens per day.
    llm_max_output_tokens: int = 16384

    # Postgres connection string (Neon pooled endpoint). Optional: without it the planner still
    # works, but saving/sharing trips is unavailable and LLM calls aren't logged.
    database_url: SecretStr | None = None

    # Geocoding (map coordinates). Nominatim's policy requires an identifying User-Agent;
    # an email is optional but lets them contact you instead of blocking you.
    geocoder_provider: str = "nominatim"
    nominatim_url: str = "https://nominatim.openstreetmap.org"
    geocoder_user_agent: str = "ai-trip-planner/0.1"
    geocoder_email: str | None = None

    # Abuse protection (0 disables a limit). "LLM" = generate / stream / refine requests.
    rate_limit_llm_per_minute: int = 6
    rate_limit_llm_per_day: int = 60
    llm_daily_cap: int = 500  # all clients together, per UTC day
    rate_limit_other_per_minute: int = 60  # map, weather, saving/loading trips
    max_request_bytes: int = 256_000

    # Comma-separated list of origins allowed to call the API from a browser.
    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def gemini_fallback_model_list(self) -> list[str]:
        return [m.strip() for m in self.gemini_fallback_models.split(",") if m.strip()]

    @property
    def llm_configured(self) -> bool:
        return self.gemini_api_key is not None and bool(self.gemini_api_key.get_secret_value())


@lru_cache
def get_settings() -> Settings:
    return Settings()
