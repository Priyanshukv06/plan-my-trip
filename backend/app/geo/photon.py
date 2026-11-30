"""Photon geocoder (Komoot's OpenStreetMap search, https://photon.komoot.io). Free, no key.

Photon matches loosely (typos, word order, transliterated names), so it finds many places that
Nominatim's stricter search misses: small-town sights, ghats, havelis, local markets. It's used
only as a fallback after Nominatim, at a gentle rate, with an identifying User-Agent.
"""

import math
from typing import Any

import httpx

from app.geo.base import GeoArea, GeocodeError, GeoPoint
from app.geo.nominatim import RateLimiter

# Photon "type" values that describe an area rather than a specific place.
AREA_TYPES = {"country", "state", "county", "city", "district", "locality"}


def parse_feature(feature: dict[str, Any]) -> GeoArea:
    lng, lat = (float(v) for v in feature["geometry"]["coordinates"][:2])
    props = feature.get("properties", {})
    extent = props.get("extent")  # [west, north, east, south]
    if extent and len(extent) == 4:
        west, north, east, south = (float(v) for v in extent)
    else:
        west = east = lng
        south = north = lat
    values = (lat, lng, south, north, west, east)
    if not all(math.isfinite(v) for v in values) or not (
        -90 <= lat <= 90 and -180 <= lng <= 180 and south <= north and west <= east
    ):
        raise ValueError("invalid photon coordinates")
    return GeoArea(
        center=GeoPoint(lat=lat, lng=lng),
        south=south,
        west=west,
        north=north,
        east=east,
        precision="area" if props.get("type") in AREA_TYPES else "place",
    )


class PhotonGeocoder:
    name = "photon"

    def __init__(
        self,
        *,
        base_url: str = "https://photon.komoot.io",
        user_agent: str,
        timeout_seconds: float = 8.0,
        limiter: RateLimiter | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers={"User-Agent": user_agent},
            timeout=timeout_seconds,
            transport=transport,
        )
        self._limiter = limiter or RateLimiter(interval=0.5)

    async def search(self, query: str, *, within: GeoArea | None = None) -> GeoArea | None:
        params: dict[str, str | int] = {"q": query, "limit": 1, "lang": "en"}
        if within is not None:
            params["bbox"] = f"{within.west},{within.south},{within.east},{within.north}"
        await self._limiter.wait()
        try:
            response = await self._client.get("/api/", params=params)
        except httpx.HTTPError as exc:
            raise GeocodeError(f"photon request failed: {exc!r}") from exc
        if response.status_code != 200:
            raise GeocodeError(f"photon returned HTTP {response.status_code}")
        try:
            features = response.json().get("features") or []
            return parse_feature(features[0]) if features else None
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise GeocodeError(f"unexpected photon response: {exc!r}") from exc

    async def aclose(self) -> None:
        await self._client.aclose()


class ChainGeocoder:
    """Asks each geocoder in turn until one finds a specific place.

    A result that is only an area ("the city of Udaipur") is kept as a fallback answer but the
    next geocoder still gets a chance to find the actual venue. Errors from one provider don't
    stop the chain; they're raised only if every provider failed.
    """

    def __init__(self, *geocoders: Any) -> None:
        self._geocoders = geocoders
        self.name = "+".join(g.name for g in geocoders)

    async def search(self, query: str, *, within: GeoArea | None = None) -> GeoArea | None:
        fallback: GeoArea | None = None
        errors: list[GeocodeError] = []
        for geocoder in self._geocoders:
            try:
                result = await geocoder.search(query, within=within)
            except GeocodeError as exc:
                errors.append(exc)
                continue
            if result is not None and result.precision != "area":
                return result
            fallback = fallback or result
        if fallback is None and len(errors) == len(self._geocoders):
            raise errors[-1]
        return fallback

    async def aclose(self) -> None:
        for geocoder in self._geocoders:
            await geocoder.aclose()
