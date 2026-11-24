"""OpenStreetMap Nominatim geocoder.

Usage policy (https://operations.osmfoundation.org/policies/nominatim/): at most 1 request per
second for the whole application, an identifying User-Agent, and results must be cached.
All three are enforced here and in `CachedGeocoder`.
"""

import asyncio
import logging
import math
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from app.geo.base import GeoArea, GeocodeError, GeoPoint

logger = logging.getLogger(__name__)


class RateLimiter:
    """Allows one call per `interval` seconds across all concurrent callers."""

    def __init__(
        self,
        interval: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._interval = interval
        self._clock = clock
        self._sleep = sleep
        self._lock = asyncio.Lock()
        self._next_allowed = 0.0

    async def wait(self) -> None:
        async with self._lock:
            delay = self._next_allowed - self._clock()
            if delay > 0:
                await self._sleep(delay)
            self._next_allowed = self._clock() + self._interval


def parse_result(item: dict[str, Any]) -> GeoArea:
    south, north, west, east = (float(v) for v in item["boundingbox"])
    lat, lng = float(item["lat"]), float(item["lon"])
    if not all(math.isfinite(v) for v in (lat, lng, south, north, west, east)) or not (
        -90 <= south <= north <= 90
        and -180 <= west <= east <= 180
        and -90 <= lat <= 90
        and -180 <= lng <= 180
    ):
        raise ValueError("invalid geocoder coordinates")
    return GeoArea(
        center=GeoPoint(lat=float(item["lat"]), lng=float(item["lon"])),
        south=south,
        west=west,
        north=north,
        east=east,
        precision="area"
        if item.get("class") in {"boundary", "place"}
        or item.get("addresstype")
        in {"city", "town", "suburb", "neighbourhood", "country", "state", "county"}
        else "place",
    )


class NominatimGeocoder:
    name = "nominatim"

    def __init__(
        self,
        *,
        base_url: str,
        user_agent: str,
        email: str | None = None,
        timeout_seconds: float = 10.0,
        limiter: RateLimiter | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers={"User-Agent": user_agent, "Accept-Language": "en"},
            timeout=timeout_seconds,
            transport=transport,
        )
        self._email = email
        self._limiter = limiter or RateLimiter(interval=1.1)

    async def search(self, query: str, *, within: GeoArea | None = None) -> GeoArea | None:
        params: dict[str, str | int] = {"q": query, "format": "jsonv2", "limit": 1}
        if within is not None:
            # viewbox is lon/lat: left,top,right,bottom. bounded=1 = only results inside it.
            params["viewbox"] = f"{within.west},{within.north},{within.east},{within.south}"
            params["bounded"] = 1
        if self._email:
            params["email"] = self._email

        await self._limiter.wait()
        try:
            response = await self._client.get("/search", params=params)
        except httpx.HTTPError as exc:
            raise GeocodeError(f"nominatim request failed: {exc!r}") from exc
        if response.status_code != 200:
            raise GeocodeError(f"nominatim returned HTTP {response.status_code}")
        try:
            results = response.json()
            return parse_result(results[0]) if results else None
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise GeocodeError(f"unexpected nominatim response: {exc!r}") from exc

    async def aclose(self) -> None:
        await self._client.aclose()
