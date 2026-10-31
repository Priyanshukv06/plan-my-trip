"""Live geocoding smoke test: one real itinerary (LLM), located twice with real Nominatim.

The first pass shows real lookups (~1 s each, policy-limited); the second pass must be served
entirely from the cache (Postgres if DATABASE_URL is set, otherwise memory).
Run from backend/:  python -m scripts.smoke_locate ["trip description"]
"""

import asyncio
import sys
import time

from app.config import get_settings
from app.db.database import Database
from app.geo.factory import build_geocoder
from app.llm.factory import build_provider
from app.schemas.trip_request import TripPreferences, TripRequest
from app.services.itinerary_service import generate_itinerary
from app.services.locate import locate_itinerary


async def run_pass(geocoder, itinerary, label: str) -> None:
    started = time.perf_counter()
    lookups_before = geocoder.lookups
    titles = {
        s.id: f"Day {d.day_number} {s.title} @ {s.location}"
        for d in itinerary.days
        for s in d.stops
    }
    async for event in locate_itinerary(geocoder, itinerary):
        if event.kind == "area":
            box = event.area
            print(f"[{label}] destination area: {'found' if box else 'NOT FOUND'}")
        elif event.kind == "point" and label == "first":
            where = (
                f"{event.point.lat:.4f},{event.point.lng:.4f}" if event.point else "-- not found"
            )
            print(f"    {where:<22} {titles[event.stop_id]}")
        elif event.kind == "done":
            seconds = time.perf_counter() - started
            print(
                f"[{label}] found {event.found}/{event.found + event.missing} in {seconds:.1f}s, "
                f"upstream lookups {geocoder.lookups - lookups_before}"
            )


async def main() -> int:
    description = sys.argv[1] if len(sys.argv) > 1 else "2 days in Lisbon, food and viewpoints"
    settings = get_settings()
    db = Database(settings.database_url.get_secret_value()) if settings.database_url else None
    geocoder = build_geocoder(settings, db)
    try:
        request = TripRequest(description=description, preferences=TripPreferences(days=2))
        itinerary = (await generate_itinerary(build_provider(settings), request)).itinerary
        print(f"itinerary: {itinerary.title} | {itinerary.destination}")
        await run_pass(geocoder, itinerary, "first")
        await run_pass(build_geocoder(settings, db), itinerary, "second (fresh cache object)")
    finally:
        await geocoder.aclose()
        if db:
            await db.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
