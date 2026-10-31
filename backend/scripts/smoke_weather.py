"""Live weather loop: plan a trip (LLM) -> real forecast (Open-Meteo) -> weather-aware refine.

Run from backend/:  python -m scripts.smoke_weather ["description"] [days_from_today=1]
Costs 1-2 LLM calls. Prints the per-day weather, the suggestion, and what the refine changed.
"""

import asyncio
import sys
from datetime import date, timedelta

from app.config import get_settings
from app.db.database import Database
from app.geo.factory import build_geocoder
from app.llm.factory import build_provider
from app.schemas.itinerary import Itinerary
from app.schemas.trip_request import TripPreferences, TripRequest
from app.services.itinerary_service import generate_itinerary, refine_itinerary
from app.services.weather import OUTDOOR_CATEGORIES, trip_weather
from app.weather.open_meteo import OpenMeteoClient


def outline(itinerary: Itinerary) -> None:
    for day in itinerary.days:
        stops = ", ".join(
            f"{s.title}{' [outdoor]' if s.category in OUTDOOR_CATEGORIES else ''}"
            for s in day.stops
        )
        print(f"    Day {day.day_number}: {stops}")


async def main() -> int:
    description = sys.argv[1] if len(sys.argv) > 1 else "3 days in Kyoto: gardens, hikes, temples"
    start = date.today() + timedelta(days=int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    settings = get_settings()
    db = Database(settings.database_url.get_secret_value()) if settings.database_url else None
    geocoder, weather_client = build_geocoder(settings, db), OpenMeteoClient()
    provider = build_provider(settings)
    try:
        request = TripRequest(
            description=description, preferences=TripPreferences(days=3, start_date=start)
        )
        plan = (await generate_itinerary(provider, request)).itinerary
        print(f"plan: {plan.title} | {plan.destination} | starts {start}")
        outline(plan)

        weather = await trip_weather(geocoder, weather_client, plan, start)
        print("\nweather:")
        for day in weather.days:
            print(
                f"    Day {day.day_number} {day.date} [{day.source}] {day.summary}, "
                f"rain {day.precipitation_probability}% / {day.precipitation_mm} mm, "
                f"{day.temp_min}-{day.temp_max} C, wet={day.wet}, outdoor={day.outdoor_stops}"
            )
        if not weather.suggestion:
            print("\nno weather risk to outdoor stops: nothing to adjust")
            return 0

        print(f"\nsuggestion sent to refine:\n    {weather.suggestion}\n")
        adjusted = (await refine_itinerary(provider, plan, weather.suggestion)).itinerary
        print("adjusted plan:")
        outline(adjusted)
        after = await trip_weather(geocoder, weather_client, adjusted, start)
        risky_before = sum(len(d.outdoor_stops) for d in weather.days if d.wet)
        risky_after = sum(len(d.outdoor_stops) for d in after.days if d.wet)
        print(f"\noutdoor stops on wet days: {risky_before} before -> {risky_after} after")
        return 0
    finally:
        await geocoder.aclose()
        await weather_client.aclose()
        if db:
            await db.dispose()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
