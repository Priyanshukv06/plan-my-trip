"""Finds map coordinates for every stop of an itinerary, as a stream of events.

Strategy, per stop:
  1. Geocode the destination once ("Kyoto, Japan") to get its area.
  2. Search the stop's `location` text, restricted to that area (padded so day trips count).
  3. If nothing is found, search "<title>, <destination>" in the same area.
  4. Still nothing: report the stop as not found (it stays in the list, just not on the map).
Restricting results to the destination's area is what stops "Old Town" matching another country.

Events: area (destination box or None) -> point (one per stop, coords or None) -> done.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

from app.geo.base import GeoArea, GeocodeError, Geocoder, GeoPoint, distance_km
from app.schemas.itinerary import Itinerary, Stop

logger = logging.getLogger(__name__)

MAX_STOPS_PER_REQUEST = 100
# How far from the destination's centre an unrestricted last-resort match may be. Wide enough
# for a road trip or a region ("South coast of Iceland"), far too small to cross continents.
MAX_DISTANCE_FROM_AREA_KM = 300.0


@dataclass(frozen=True)
class LocateEvent:
    kind: Literal["area", "point", "done"]
    stop_id: str | None = None
    point: GeoPoint | None = None
    area: GeoArea | None = None
    found: int = 0
    missing: int = 0
    skipped: int = 0
    status: str = "unresolved"


@runtime_checkable
class SupportsPrefetch(Protocol):
    async def prefetch(self, queries: list[tuple[str, GeoArea | None]]) -> None: ...


def _queries(stop: Stop, destination: str) -> list[str]:
    """Search texts to try for a stop, most specific first.

    The LLM's `location` is often just an area ("Old Town, Prague"); searching it alone returns
    the district's centre, so several stops land on one point. The venue name plus that area
    finds the actual place; the plain location and "name, city" are the fallbacks.
    """
    title, location = stop.title.strip(), stop.location.strip()
    venue_in_area = location if title.lower() in location.lower() else f"{title}, {location}"
    return [
        venue_in_area if location else title,
        location,
        f"{title}, {destination}" if destination else title,
    ]


async def _nearby_unbounded(geocoder: Geocoder, stop: Stop, area: GeoArea) -> GeoPoint | None:
    """Last resort for trips wider than the destination's box (road trips, regions): search
    without the area restriction, but only accept a result near the destination, so a stop
    can still never land in another country."""
    query = stop.location.strip() or stop.title.strip()
    result = await geocoder.search(query) if query else None
    if (
        result is None
        or result.precision == "area"
        or distance_km(result.center, area.center) > MAX_DISTANCE_FROM_AREA_KM
    ):
        return None
    return result.center


async def _first_match(
    geocoder: Geocoder, queries: list[str], within: GeoArea | None
) -> GeoPoint | None:
    for query in dict.fromkeys(q.strip() for q in queries if q.strip()):
        result = await geocoder.search(query, within=within)
        if result is not None and result.precision != "area":
            return result.center
    return None


async def locate_itinerary(geocoder: Geocoder, itinerary: Itinerary) -> AsyncIterator[LocateEvent]:
    deadline = asyncio.get_running_loop().time() + 120
    destination = itinerary.destination.strip()
    area: GeoArea | None = None
    try:
        async with asyncio.timeout(12):
            area = await geocoder.search(destination) if destination else None
    except (GeocodeError, TimeoutError) as exc:
        logger.warning("could not geocode destination: %s", type(exc).__name__)
    yield LocateEvent("area", area=area)
    within = area.expanded() if area else None

    found = missing = 0
    all_stops = [stop for day in itinerary.days for stop in day.stops]
    stops = all_stops[:MAX_STOPS_PER_REQUEST]
    if isinstance(geocoder, SupportsPrefetch):  # warm the cache with one DB round trip
        try:
            async with asyncio.timeout(5):
                await geocoder.prefetch(
                    [(query, within) for stop in stops for query in _queries(stop, destination)]
                )
        except TimeoutError:
            logger.warning("geocode prefetch timed out")
    for stop in stops:
        if stop.lat is not None and stop.lng is not None:  # already located earlier
            found += 1
            yield LocateEvent(
                "point", stop_id=stop.id, point=GeoPoint(stop.lat, stop.lng), status="provided"
            )
            continue
        try:
            async with asyncio.timeout(
                min(12, max(0, deadline - asyncio.get_running_loop().time()))
            ):
                point = (
                    await _first_match(geocoder, _queries(stop, destination), within)
                    if area
                    else None
                )
                if point is None and area is not None:
                    point = await _nearby_unbounded(geocoder, stop, area)
        except (GeocodeError, TimeoutError) as exc:
            logger.warning("geocoding failed: %s", type(exc).__name__)
            point = None
        if point is None:
            missing += 1
        else:
            found += 1
        yield LocateEvent(
            "point", stop_id=stop.id, point=point, status="approximate" if point else "unresolved"
        )

    skipped = len(all_stops) - len(stops)
    for stop in all_stops[len(stops) :]:
        yield LocateEvent("point", stop_id=stop.id, status="skipped")
    logger.info("located %d/%d stops; skipped=%d", found, len(all_stops), skipped)
    yield LocateEvent("done", found=found, missing=missing + skipped, skipped=skipped)
