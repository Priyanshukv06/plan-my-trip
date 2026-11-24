"""Open-Meteo client (free, no API key). Forecast covers about today..today+15 days; the
archive API serves past dates (used for "typical weather" from the same dates last year)."""

from dataclasses import dataclass
from datetime import date
from math import isfinite
from typing import Any

import httpx

from app.services.cache import AsyncCache, CacheBusyError

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_DAYS = 16  # today plus 15 days


class WeatherError(Exception):
    """Open-Meteo failed or answered with something unexpected."""


@dataclass(frozen=True)
class DailyWeather:
    date: date
    code: int | None
    temp_max: float | None
    temp_min: float | None
    precipitation_mm: float | None
    precipitation_probability: int | None  # forecast only


def _at(values: list[Any] | None, index: int) -> Any:
    if values is None:
        return None
    if not isinstance(values, list):
        raise ValueError("weather field must be an array")
    value = values[index] if index < len(values) else None
    if value is not None and (type(value) not in (int, float) or not isfinite(value)):
        raise ValueError("weather value must be a finite number")
    return value


def parse_daily(payload: dict[str, Any]) -> list[DailyWeather]:
    try:
        daily = payload["daily"]
        if not isinstance(daily, dict) or not isinstance(daily.get("time"), list):
            raise ValueError("daily times must be an array")
        days = []
        for index, day in enumerate(daily["time"]):
            probability = _at(daily.get("precipitation_probability_max"), index)
            if probability is not None and not 0 <= probability <= 100:
                raise ValueError("weather probability outside 0..100")
            days.append(
                DailyWeather(
                    date=date.fromisoformat(day),
                    code=_at(daily.get("weather_code"), index),
                    temp_max=_at(daily.get("temperature_2m_max"), index),
                    temp_min=_at(daily.get("temperature_2m_min"), index),
                    precipitation_mm=_at(daily.get("precipitation_sum"), index),
                    precipitation_probability=None if probability is None else int(probability),
                )
            )
        return days
    except (KeyError, TypeError, ValueError) as exc:
        raise WeatherError("unexpected open-meteo response") from exc


class OpenMeteoClient:
    def __init__(
        self, *, timeout_seconds: float = 10.0, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._client = httpx.AsyncClient(timeout=timeout_seconds, transport=transport)
        self._cache = AsyncCache(max_entries=512, max_pending=16)

    async def _daily(self, url: str, lat: float, lng: float, start: date, end: date, fields: str):
        key = (url, round(lat, 4), round(lng, 4), start, end, fields)
        try:
            return await self._cache.get(
                key,
                lambda: self._fetch_daily(url, lat, lng, start, end, fields),
                ttl=900 if url == FORECAST_URL else 86400,
            )
        except CacheBusyError as exc:
            raise WeatherError("weather queue full") from exc

    async def _fetch_daily(
        self, url: str, lat: float, lng: float, start: date, end: date, fields: str
    ):
        params = {
            "latitude": f"{lat:.4f}",
            "longitude": f"{lng:.4f}",
            "daily": fields,
            "timezone": "auto",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        }
        try:
            response = await self._client.get(url, params=params)
        except httpx.HTTPError as exc:
            raise WeatherError(f"open-meteo request failed: {exc!r}") from exc
        if response.status_code != 200:
            raise WeatherError(f"open-meteo HTTP {response.status_code}")
        try:
            return parse_daily(response.json())
        except ValueError as exc:
            raise WeatherError("open-meteo returned invalid JSON") from exc

    async def forecast(self, lat: float, lng: float, start: date, end: date) -> list[DailyWeather]:
        fields = (
            "weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_sum,precipitation_probability_max"
        )
        return await self._daily(FORECAST_URL, lat, lng, start, end, fields)

    async def history(self, lat: float, lng: float, start: date, end: date) -> list[DailyWeather]:
        fields = "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum"
        return await self._daily(ARCHIVE_URL, lat, lng, start, end, fields)

    async def aclose(self) -> None:
        await self._cache.aclose()
        await self._client.aclose()
