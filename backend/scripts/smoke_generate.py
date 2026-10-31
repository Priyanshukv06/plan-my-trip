"""Live smoke test: one REAL LLM call through the full pipeline (prompt -> provider -> validate).

Unit tests mock the LLM; this catches what mocks can't (bad model name, schema keywords the
provider rejects, .env not loaded...). Costs one API call.

Run from backend/:  python -m scripts.smoke_generate ["optional trip description"]
"""

import asyncio
import sys

from app.config import get_settings
from app.llm.base import LLMError
from app.llm.factory import build_provider
from app.schemas.trip_request import TripPreferences, TripRequest
from app.services.itinerary_service import InvalidLLMResponseError, generate_itinerary


async def main() -> int:
    description = sys.argv[1] if len(sys.argv) > 1 else "A weekend in Lisbon, love food and views"
    settings = get_settings()
    try:
        provider = build_provider(settings)
        request = TripRequest(description=description, preferences=TripPreferences(days=2))
        outcome = await generate_itinerary(provider, request)
    except (LLMError, InvalidLLMResponseError) as exc:
        print(f"FAILED: {type(exc).__name__}: {exc}")
        return 1

    itinerary, result = outcome.itinerary, outcome.last_result
    print(f"OK  model={result.model} attempts={outcome.attempts} latency={result.latency_ms}ms")
    print(
        f"    tokens in={result.usage.input_tokens} out={result.usage.output_tokens} "
        f"thinking={result.usage.thinking_tokens}"
    )
    print(f"    {itinerary.title} | {itinerary.destination} | {len(itinerary.days)} days")
    for day in itinerary.days:
        print(f"    Day {day.day_number}: {day.title} ({len(day.stops)} stops)")
        for stop in day.stops:
            print(f"      {stop.time:>9}  [{stop.category}] {stop.title} @ {stop.location}")
    if itinerary.budget:
        print(f"    Budget: {itinerary.budget.total} {itinerary.budget.currency} per person")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
