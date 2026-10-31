from typing import Annotated

from fastapi import Depends, Request

from app.config import Settings, get_settings
from app.db.database import Database
from app.geo.base import Geocoder
from app.geo.factory import build_geocoder
from app.llm.base import LLMProvider
from app.llm.factory import build_provider
from app.weather.open_meteo import OpenMeteoClient

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_llm_provider(settings: SettingsDep) -> LLMProvider:
    # Raises LLMError(NOT_CONFIGURED) -> 503 via the error handler.
    return build_provider(settings)


ProviderDep = Annotated[LLMProvider, Depends(get_llm_provider)]


class DatabaseUnavailableError(Exception):
    """DATABASE_URL is not set, so features that need storage are off."""


def get_optional_db(request: Request) -> Database | None:
    """The app's database, or None when not configured (call logging is then skipped)."""
    return getattr(request.app.state, "db", None)


def get_db(db: Annotated[Database | None, Depends(get_optional_db)]) -> Database:
    if db is None:
        raise DatabaseUnavailableError
    return db


OptionalDbDep = Annotated[Database | None, Depends(get_optional_db)]
DbDep = Annotated[Database, Depends(get_db)]


def get_geocoder(request: Request, settings: SettingsDep) -> Geocoder:
    geocoder = getattr(request.app.state, "geocoder", None)
    if geocoder is None:  # created lazily so it also works without the lifespan (scripts)
        geocoder = build_geocoder(settings, getattr(request.app.state, "db", None))
        request.app.state.geocoder = geocoder
    return geocoder


GeocoderDep = Annotated[Geocoder, Depends(get_geocoder)]


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def limit_llm(request: Request) -> None:
    """Dependency for endpoints that call the LLM (raises RateLimitExceededError -> 429)."""
    request.app.state.limits.check_llm(client_key(request))


def limit_other(request: Request) -> None:
    request.app.state.limits.check_other(client_key(request))


def get_weather_client(request: Request) -> OpenMeteoClient:
    client = getattr(request.app.state, "weather", None)
    if client is None:
        client = OpenMeteoClient()
        request.app.state.weather = client
    return client


WeatherClientDep = Annotated[OpenMeteoClient, Depends(get_weather_client)]
